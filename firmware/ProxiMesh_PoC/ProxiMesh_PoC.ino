#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <LittleFS.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// ProxiMesh minimal proof of concept
// ESP32 creates a Wi-Fi AP and serves a small browser-based file transfer UI.
// Files are staged in the ESP32's internal flash filesystem (LittleFS), not microSD.

// ---------------- User configuration ----------------
static const char *AP_SSID = "ProxiMesh-PoC";
static const char *AP_PASSWORD = "proximesh123";  // WPA2 password: >= 8 characters
static constexpr uint8_t LCD_ADDRESS = 0x27;       // Common values: 0x27 or 0x3F
static constexpr uint8_t LCD_COLUMNS = 16;
static constexpr uint8_t LCD_ROWS = 2;
static constexpr uint8_t I2C_SDA_PIN = 21;         // Typical ESP32-WROOM DevKit pins
static constexpr uint8_t I2C_SCL_PIN = 22;
static constexpr size_t MAX_UPLOAD_BYTES = 512 * 1024;  // Conservative 512 KiB PoC limit
// -----------------------------------------------------

WebServer server(80);
LiquidCrystal_I2C lcd(LCD_ADDRESS, LCD_COLUMNS, LCD_ROWS);
File uploadFile;

String uploadName;
String uploadPath;
size_t uploadBytes = 0;
bool uploadFailed = false;
bool uploadInProgress = false;
int uploadErrorCode = 500;
String uploadErrorMessage = "Upload failed while writing to internal flash.";

String previousLcdLine0;
String previousLcdLine1;
unsigned long lastIdleUiUpdate = 0;

String fitLine(String value) {
  if (value.length() > LCD_COLUMNS) value = value.substring(0, LCD_COLUMNS);
  while (value.length() < LCD_COLUMNS) value += ' ';
  return value;
}

void setLcd(const String &line0, const String &line1) {
  String a = fitLine(line0);
  String b = fitLine(line1);
  if (a != previousLcdLine0) {
    lcd.setCursor(0, 0);
    lcd.print(a);
    previousLcdLine0 = a;
  }
  if (b != previousLcdLine1) {
    lcd.setCursor(0, 1);
    lcd.print(b);
    previousLcdLine1 = b;
  }
}

String formatBytes(size_t bytes) {
  if (bytes < 1024) return String(bytes) + " B";
  if (bytes < 1024UL * 1024UL) return String(bytes / 1024.0, 1) + " KB";
  return String(bytes / (1024.0 * 1024.0), 2) + " MB";
}

// Keep names simple so a received filename cannot escape the LittleFS root.
String sanitizeFilename(String raw) {
  raw.replace("\\", "/");
  int slash = raw.lastIndexOf('/');
  if (slash >= 0) raw = raw.substring(slash + 1);

  String clean;
  clean.reserve(raw.length());
  for (size_t i = 0; i < raw.length(); ++i) {
    char c = raw[i];
    if (c == ' ') {
      clean += '_';
    } else if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
               (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-') {
      clean += c;
    }
  }
  while (clean.startsWith(".")) clean.remove(0, 1);
  while (clean.indexOf("..") >= 0) clean.replace("..", ".");
  if (clean.length() > 48) clean = clean.substring(0, 48);
  return clean;
}

bool isSafeStoredFilename(const String &name) {
  if (name.length() == 0 || name.length() > 48 || name.startsWith(".")) return false;
  if (name.indexOf("..") >= 0 || name.indexOf('/') >= 0 || name.indexOf('\\') >= 0) return false;
  for (size_t i = 0; i < name.length(); ++i) {
    char c = name[i];
    bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
              (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
    if (!ok) return false;
  }
  return true;
}

String htmlEscape(const String &input) {
  String out;
  out.reserve(input.length() + 8);
  for (size_t i = 0; i < input.length(); ++i) {
    char c = input[i];
    if (c == '&') out += "&amp;";
    else if (c == '<') out += "&lt;";
    else if (c == '>') out += "&gt;";
    else if (c == '"') out += "&quot;";
    else if (c == '\'') out += "&#39;";
    else out += c;
  }
  return out;
}

String buildFileListHtml() {
  String rows;
  File root = LittleFS.open("/");
  if (!root) return "<p>Could not open internal file storage.</p>";

  File file = root.openNextFile();
  bool found = false;
  while (file) {
    if (!file.isDirectory()) {
      found = true;
      String name = String(file.name());
      if (name.startsWith("/")) name.remove(0, 1);
      size_t size = file.size();
      String safeName = htmlEscape(name);
      String encodedName = name; // Stored names are restricted to letters, digits, dot, _ and -.
      rows += "<div class='file'><div><b>" + safeName + "</b><small>" + formatBytes(size) +
              "</small></div><div class='actions'><a class='btn' href='/download?name=" + encodedName +
              "'>Download</a><button class='danger' onclick=\"deleteFile('" + encodedName +
              "')\">Delete</button></div></div>";
    }
    file = root.openNextFile();
  }
  root.close();
  if (!found) rows = "<p class='empty'>No files stored yet. Upload a file to begin.</p>";
  return rows;
}

void handleRoot() {
  size_t total = LittleFS.totalBytes();
  size_t used = LittleFS.usedBytes();
  String page = R"rawliteral(
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ProxiMesh PoC</title>
<style>
:root{color-scheme:dark;--bg:#10131b;--panel:#1b2230;--line:#303a4d;--text:#edf2fb;--muted:#a8b4c8;--accent:#7ce0c3;--warn:#ff9b9b}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at top,#202a3a,var(--bg) 60%);color:var(--text);font:16px system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:760px;margin:32px auto;padding:0 16px}.brand{font-weight:800;letter-spacing:.12em;color:var(--accent);font-size:13px}.hero h1{margin:8px 0;font-size:clamp(28px,6vw,42px)}.hero p{color:var(--muted);line-height:1.5}
.card{background:rgba(27,34,48,.94);border:1px solid var(--line);border-radius:18px;padding:20px;margin:16px 0;box-shadow:0 10px 30px #0002}.card h2{margin:0 0 12px;font-size:18px}
input[type=file]{display:block;width:100%;padding:14px;border:1px dashed #53617a;border-radius:12px;background:#131925;color:var(--muted)}button,.btn{border:0;border-radius:10px;padding:10px 14px;font:inherit;font-weight:700;background:var(--accent);color:#10231f;cursor:pointer;text-decoration:none;display:inline-block}button:disabled{opacity:.5;cursor:wait}.danger{background:#51303b;color:#ffdce3}.file{display:flex;gap:12px;justify-content:space-between;align-items:center;padding:12px 0;border-top:1px solid var(--line)}.file small{display:block;color:var(--muted);margin-top:3px}.actions{display:flex;gap:8px;align-items:center}.actions button,.actions .btn{font-size:13px;padding:8px 10px}.empty,.note{color:var(--muted)}.bar{height:9px;background:#0e121a;border-radius:99px;overflow:hidden;margin:14px 0}.bar span{display:block;height:100%;width:0;background:var(--accent);transition:width .1s}.status{min-height:24px;color:var(--accent);overflow-wrap:anywhere}.meta{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}.pill{font-size:12px;color:var(--muted);border:1px solid var(--line);border-radius:99px;padding:5px 9px}
@media(max-width:520px){.file{align-items:flex-start;flex-direction:column}.actions{width:100%}}
</style></head><body><main><div class="hero"><div class="brand">EMBEDDED NETWORKING / PROTOTYPE 01</div><h1>ProxiMesh</h1><p>A tiny file-transfer testbed. Send a file from this computer to the ESP32, then download it back. The file is staged in the ESP32's internal flash filesystem.</p><div class="meta"><span class="pill">Wi-Fi + TCP</span><span class="pill">No cloud</span><span class="pill">No microSD</span></div></div>
<section class="card"><h2>1 · Upload to this node</h2><input id="file" type="file"><p><button id="uploadBtn" onclick="uploadFile()">Upload file</button></p><div class="bar"><span id="progress"></span></div><div class="status" id="status">Ready.</div><p class="note">Proof-of-concept upload limit: 512 KiB per file. Total space depends on the selected flash partition.</p></section>
<section class="card"><h2>2 · Files on this node</h2><p class="note" id="storage"></p><div id="files">FILE_LIST_PLACEHOLDER</div></section>
<section class="card"><h2>What this proves</h2><p class="note">The computer is the file source/sink; the ESP32 is the wireless endpoint. This is a single-node TCP transfer demo, not yet ESP-to-ESP mesh transfer.</p></section>
<script>
async function uploadFile(){const input=document.getElementById('file');if(!input.files.length){document.getElementById('status').textContent='Choose a file first.';return;}const f=input.files[0];const btn=document.getElementById('uploadBtn');btn.disabled=true;document.getElementById('progress').style.width='0%';document.getElementById('status').textContent='Uploading '+f.name+'…';const form=new FormData();form.append('file',f,f.name);const xhr=new XMLHttpRequest();xhr.open('POST','/upload');xhr.upload.onprogress=e=>{if(e.lengthComputable){const pct=Math.round(100*e.loaded/e.total);document.getElementById('progress').style.width=pct+'%';document.getElementById('status').textContent='Uploading… '+pct+'%';}};xhr.onload=()=>{btn.disabled=false;if(xhr.status>=200&&xhr.status<300){document.getElementById('progress').style.width='100%';document.getElementById('status').textContent='Upload complete. '+xhr.responseText;setTimeout(()=>location.reload(),700);}else{document.getElementById('status').textContent='Upload failed ('+xhr.status+'): '+xhr.responseText;}};xhr.onerror=()=>{btn.disabled=false;document.getElementById('status').textContent='Network error. Check that you are still connected to ProxiMesh-PoC.';};xhr.send(form);}
async function deleteFile(name){if(!confirm('Delete '+name+' from the ESP32?'))return;const body=new URLSearchParams({name});const r=await fetch('/delete',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body});if(r.ok)location.reload();else alert('Delete failed: '+await r.text());}
</script></main></body></html>
)rawliteral";
  page.replace("FILE_LIST_PLACEHOLDER", buildFileListHtml());
  page.replace("<p class=\"note\" id=\"storage\"></p>", "<p class=\"note\" id=\"storage\">" + formatBytes(used) + " used / " + formatBytes(total - used) + " free.</p>");
  server.send(200, "text/html; charset=utf-8", page);
}

void handleDownload() {
  String name = server.arg("name");
  if (!isSafeStoredFilename(name)) {
    server.send(400, "text/plain", "Invalid filename.");
    return;
  }
  String path = "/" + name;
  File file = LittleFS.open(path, "r");
  if (!file || file.isDirectory()) {
    if (file) file.close();
    server.send(404, "text/plain", "File not found.");
    return;
  }
  server.sendHeader("Content-Disposition", "attachment; filename=\"" + name + "\"");
  server.sendHeader("Cache-Control", "no-store");
  server.streamFile(file, "application/octet-stream");
  file.close();
  Serial.printf("[FILE] Downloaded %s\n", name.c_str());
  setLcd("FILE DOWNLOAD", name);
}

void handleDelete() {
  String name = server.arg("name");
  if (!isSafeStoredFilename(name)) {
    server.send(400, "text/plain", "Invalid filename.");
    return;
  }
  String path = "/" + name;
  if (!LittleFS.exists(path)) {
    server.send(404, "text/plain", "File not found.");
    return;
  }
  if (!LittleFS.remove(path)) {
    server.send(500, "text/plain", "Could not delete file.");
    return;
  }
  Serial.printf("[FILE] Deleted %s\n", name.c_str());
  setLcd("FILE DELETED", name);
  server.send(200, "text/plain", "Deleted " + name);
}

void markUploadFailure(int code, const String &message) {
  uploadFailed = true;
  uploadErrorCode = code;
  uploadErrorMessage = message;
  if (uploadFile) uploadFile.close();
  if (uploadPath.length() && LittleFS.exists(uploadPath)) LittleFS.remove(uploadPath);
  Serial.printf("[UPLOAD] ERROR: %s\n", message.c_str());
  setLcd("UPLOAD ERROR", message);
}

void handleFileUpload() {
  HTTPUpload &upload = server.upload();

  if (upload.status == UPLOAD_FILE_START) {
    uploadInProgress = true;
    uploadFailed = false;
    uploadErrorCode = 500;
    uploadErrorMessage = "Upload failed while writing to internal flash.";
    uploadBytes = 0;
    uploadName = sanitizeFilename(upload.filename);
    uploadPath = uploadName.length() ? "/" + uploadName : "";

    if (uploadName.length() == 0 || !isSafeStoredFilename(uploadName)) {
      markUploadFailure(400, "Filename must use letters, numbers, dot, dash, or underscore.");
      return;
    }
    if (LittleFS.exists(uploadPath) && !LittleFS.remove(uploadPath)) {
      markUploadFailure(500, "Could not replace the existing file.");
      return;
    }
    uploadFile = LittleFS.open(uploadPath, "w");
    if (!uploadFile) {
      markUploadFailure(507, "Could not open file; flash storage may be full.");
      return;
    }
    Serial.printf("[UPLOAD] Started: %s\n", uploadName.c_str());
    setLcd("RECEIVING FILE", uploadName);
  }
  else if (upload.status == UPLOAD_FILE_WRITE) {
    if (uploadFailed) return;
    if (uploadBytes + upload.currentSize > MAX_UPLOAD_BYTES) {
      markUploadFailure(413, "File exceeds the 512 KiB PoC limit.");
      return;
    }
    size_t written = uploadFile.write(upload.buf, upload.currentSize);
    if (written != upload.currentSize) {
      markUploadFailure(507, "Flash storage full or write failed.");
      return;
    }
    uploadBytes += written;
    if (uploadBytes % (64 * 1024) < upload.currentSize) {
      Serial.printf("[UPLOAD] %u bytes received\n", (unsigned)uploadBytes);
    }
  }
  else if (upload.status == UPLOAD_FILE_END) {
    if (uploadFile) uploadFile.close();
    uploadInProgress = false;
    if (uploadFailed) {
      if (uploadPath.length() && LittleFS.exists(uploadPath)) LittleFS.remove(uploadPath);
      setLcd("UPLOAD FAILED", "Check browser");
    } else {
      Serial.printf("[UPLOAD] Complete: %s (%u bytes)\n", uploadName.c_str(), (unsigned)uploadBytes);
      setLcd("UPLOAD COMPLETE", formatBytes(uploadBytes));
    }
  }
  else if (upload.status == UPLOAD_FILE_ABORTED) {
    uploadInProgress = false;
    if (uploadFile) uploadFile.close();
    if (uploadPath.length() && LittleFS.exists(uploadPath)) LittleFS.remove(uploadPath);
    uploadFailed = true;
    uploadErrorCode = 400;
    uploadErrorMessage = "Upload aborted.";
    setLcd("UPLOAD ABORTED", "Try again");
  }
}

void handleUploadResult() {
  if (uploadFailed) {
    server.send(uploadErrorCode, "text/plain; charset=utf-8", uploadErrorMessage);
    return;
  }
  if (!uploadName.length() || !LittleFS.exists(uploadPath)) {
    server.send(400, "text/plain; charset=utf-8", "No file was received.");
    return;
  }
  server.send(200, "text/plain; charset=utf-8", "Saved " + uploadName + " (" + formatBytes(uploadBytes) + ").");
}

void printHelp() {
  Serial.println();
  Serial.println("ProxiMesh PoC serial commands:");
  Serial.println("  help    - show commands");
  Serial.println("  status  - show AP and filesystem status");
  Serial.println("  list    - list files stored on ESP32");
  Serial.println("  clear   - delete all stored files");
  Serial.println("Open http://192.168.4.1 in a browser to upload/download files.");
}

void printStatus() {
  Serial.printf("AP SSID: %s\n", AP_SSID);
  Serial.printf("AP IP: %s\n", WiFi.softAPIP().toString().c_str());
  Serial.printf("Connected clients: %u\n", WiFi.softAPgetStationNum());
  Serial.printf("LittleFS used: %u / %u bytes\n", (unsigned)LittleFS.usedBytes(), (unsigned)LittleFS.totalBytes());
  Serial.printf("Free heap: %u bytes\n", (unsigned)ESP.getFreeHeap());
}

void listFilesSerial() {
  File root = LittleFS.open("/");
  if (!root) {
    Serial.println("Could not open filesystem root.");
    return;
  }
  bool found = false;
  File file = root.openNextFile();
  while (file) {
    if (!file.isDirectory()) {
      found = true;
      Serial.printf("  %s (%u bytes)\n", file.name(), (unsigned)file.size());
    }
    file = root.openNextFile();
  }
  root.close();
  if (!found) Serial.println("  (no files)");
}

void clearFiles() {
  if (uploadInProgress) {
    Serial.println("Cannot clear files during an upload.");
    return;
  }
  File root = LittleFS.open("/");
  if (!root) return;
  File file = root.openNextFile();
  while (file) {
    String path = String(file.name());
    file.close();
    if (!path.startsWith("/")) path = "/" + path;
    LittleFS.remove(path);
    file = root.openNextFile();
  }
  root.close();
  Serial.println("All stored files deleted.");
  setLcd("STORAGE CLEARED", "Ready");
}

void handleSerialCommands() {
  if (!Serial.available()) return;
  String command = Serial.readStringUntil('\n');
  command.trim();
  command.toLowerCase();
  if (command == "help") printHelp();
  else if (command == "status") printStatus();
  else if (command == "list") listFilesSerial();
  else if (command == "clear") clearFiles();
  else if (command.length()) Serial.println("Unknown command. Type 'help'.");
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  delay(250);
  Serial.println();
  Serial.println("Starting ProxiMesh PoC...");

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  lcd.init();
  lcd.backlight();
  setLcd("PROXIMESH POC", "Starting...");

  // For this demonstration, format the LittleFS partition if it is unformatted.
  // This is internal flash, not a microSD card.
  if (!LittleFS.begin(true)) {
    Serial.println("FATAL: Could not mount LittleFS.");
    setLcd("STORAGE ERROR", "Check partition");
    while (true) delay(1000);
  }
  Serial.printf("LittleFS ready: %u / %u bytes used\n", (unsigned)LittleFS.usedBytes(), (unsigned)LittleFS.totalBytes());

  WiFi.mode(WIFI_AP);
  WiFi.setSleep(false);
  IPAddress localIP(192, 168, 4, 1);
  IPAddress gateway(192, 168, 4, 1);
  IPAddress subnet(255, 255, 255, 0);
  WiFi.softAPConfig(localIP, gateway, subnet);
  if (!WiFi.softAP(AP_SSID, AP_PASSWORD, 1, false, 2)) {
    Serial.println("FATAL: Failed to start Wi-Fi access point.");
    setLcd("WIFI ERROR", "Restart device");
    while (true) delay(1000);
  }

  server.on("/", HTTP_GET, handleRoot);
  server.on("/download", HTTP_GET, handleDownload);
  server.on("/delete", HTTP_POST, handleDelete);
  server.on("/upload", HTTP_POST, handleUploadResult, handleFileUpload);
  server.onNotFound([]() { server.send(404, "text/plain", "Not found. Open http://192.168.4.1/"); });
  server.begin();

  Serial.println("Wi-Fi AP started.");
  Serial.printf("SSID: %s\nPassword: %s\nURL: http://%s/\n", AP_SSID, AP_PASSWORD, WiFi.softAPIP().toString().c_str());
  printHelp();
  setLcd("PROXIMESH READY", "192.168.4.1");
}

void loop() {
  server.handleClient();
  handleSerialCommands();

  if (!uploadInProgress && millis() - lastIdleUiUpdate > 3000) {
    lastIdleUiUpdate = millis();
    if (WiFi.softAPgetStationNum() > 0) {
      setLcd("CLIENT CONNECTED", "192.168.4.1");
    } else {
      setLcd("PROXIMESH READY", "Join WiFi AP");
    }
  }
  delay(2);
}
