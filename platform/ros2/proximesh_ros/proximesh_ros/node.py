"""ROS 2 node: the UGV's UWB position, forwarded to the mesh through the UGV Glyph and published for the UGV's stack.

Publishes (standard message types; a proximesh_msgs package can replace the JSON strings later):
  /proximesh/pose          geometry_msgs/PoseWithCovarianceStamped, frame `proximesh_map`, position of the tag
                           antenna; heading is not observed (identity orientation, very large rotation variance);
                           stamp = acquisition time. Not published while the fix is LOST.
  /proximesh/pose_status   std_msgs/String, JSON: validity (valid|degraded|lost), reasons, n_used, hdop, rms_m, age_ms,
                           filter (init|ok|gated|lost|off), raw (the solver's x, y before filtering), vx, vy
  /proximesh/coordination  std_msgs/String, JSON: the UGV Glyph's mesh status (motion permit and hold, zone state,
                           holder, run_enable, lease), with its age

It publishes estimates and constraints only, never motion commands.
"""
from __future__ import annotations

import json
import time

import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped
from rclpy.duration import Duration
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy, qos_profile_sensor_data
from std_msgs.msg import String

from .glyph_link import GLYPH_LINKS, RELAY_RX_PORT, RELAY_TX_PORT, open_link
from .pmloc import LOST
from .ugv_uwb import Estimate, UgvUwbBridge, UwbConfig

UNOBSERVED_VAR = 1.0e6  # z and rotations


class UgvUwbNode(Node):
    def __init__(self):
        super().__init__("proximesh_ugv_uwb")
        p = self.declare_parameter
        tag_port = p("tag_port", "/dev/ttyACM0").value
        glyph_link = p("glyph_link", "serial").value  # serial | relay | none
        glyph_port = p("glyph_port", "").value  # serial link: the Glyph's port; empty = do not forward to the mesh
        relay_tx_port = int(p("relay_tx_port", RELAY_TX_PORT).value)  # relay link: UDP port teleop listens on
        relay_rx_port = int(p("relay_rx_port", RELAY_RX_PORT).value)  # relay link: UDP port we listen on
        config_file = p("config_file", "").value
        self._frame = p("map_frame", "proximesh_map").value
        status_hz = float(p("status_hz", 2.0).value)
        if glyph_link not in GLYPH_LINKS:
            raise RuntimeError(f"parameter glyph_link must be one of {GLYPH_LINKS}, not {glyph_link!r}")
        if not config_file:
            raise RuntimeError("parameter config_file (anchor configuration JSON) is required")

        import serial  # pyserial
        self._cfg = UwbConfig.load(config_file)
        self._tag = serial.Serial(tag_port, 115200, timeout=0)
        self._glyph = open_link(glyph_link, glyph_port, relay_tx_port, relay_rx_port)
        self._bridge = UgvUwbBridge(self._cfg, self._tag, self._glyph,
                                    status_period_s=1.0 / status_hz if status_hz > 0 else 0,
                                    on_estimate=self._on_estimate)
        latched = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                             durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self._pub_pose = self.create_publisher(PoseWithCovarianceStamped, "/proximesh/pose", qos_profile_sensor_data)
        self._pub_status = self.create_publisher(String, "/proximesh/pose_status", latched)
        self._pub_coord = self.create_publisher(String, "/proximesh/coordination", latched)
        self._last_status_rx = None
        self.create_timer(0.02, self._step)
        glyph_desc = {"serial": glyph_port, "relay": f"relay udp tx {relay_tx_port} rx {relay_rx_port}"}.get(glyph_link)
        self._last_stats_log = time.monotonic()
        self.get_logger().info(f"tag {tag_port}, glyph {glyph_desc or '(none)'}, {len(self._cfg.anchors)} anchors, "
                               f"frame_id {self._cfg.frame_id}")

    def _step(self):
        self._bridge.step()
        g = self._glyph
        if g is not None and g.status_rx is not None and g.status_rx != self._last_status_rx:
            self._last_status_rx = g.status_rx
            st = dict(g.status)
            st["rx_age_s"] = round(time.monotonic() - g.status_rx, 3)
            st["link"] = g.stats()  # sent, refused, drops (relay: dropped, rx_bad)
            self._pub_coord.publish(String(data=json.dumps(st, separators=(",", ":"))))
        if g is not None and time.monotonic() - self._last_stats_log >= 30.0:
            self._last_stats_log = time.monotonic()
            self.get_logger().info(f"glyph link: {g.stats()}")

    def _on_estimate(self, e: Estimate, now_ms: int):
        f = e.fix
        age_ms = max(0, now_ms - e.t_solve_ms) + int(f.oldest_age_ms)
        self._pub_status.publish(String(data=json.dumps({
            "validity": f.validity_name, "reasons": f.reasons, "n_used": f.n_used, "used_mask": f.used_mask,
            "hdop": round(f.hdop, 2), "rms_m": round(f.rms_m, 3), "age_ms": age_ms, "seq": e.seq,
            "frame_id": self._cfg.frame_id, "filter": e.filter_state,
            "raw": {"x": round(e.raw.x, 3), "y": round(e.raw.y, 3)} if e.raw is not None else None,
            "vx": round(e.vx, 3), "vy": round(e.vy, 3)}, separators=(",", ":"))))
        if f.validity == LOST:
            return
        m = PoseWithCovarianceStamped()
        m.header.frame_id = self._frame
        m.header.stamp = (self.get_clock().now() - Duration(nanoseconds=age_ms * 1_000_000)).to_msg()
        m.pose.pose.position.x = float(f.x)
        m.pose.pose.position.y = float(f.y)
        m.pose.pose.position.z = float(self._cfg.tag_z_m)
        m.pose.pose.orientation.w = 1.0
        cov = [0.0] * 36
        cov[0], cov[1], cov[6], cov[7] = float(f.pxx), float(f.pxy), float(f.pxy), float(f.pyy)
        cov[14] = cov[21] = cov[28] = cov[35] = UNOBSERVED_VAR
        m.pose.covariance = cov
        self._pub_pose.publish(m)

    def destroy_node(self):
        if self._glyph is not None:
            self._glyph.close()
        self._tag.close()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = UgvUwbNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
