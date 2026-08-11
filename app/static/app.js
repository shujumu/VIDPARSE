const sourceInput = document.querySelector("#source-input");
const parseButton = document.querySelector("#parse-button");
const uploadButton = document.querySelector("#upload-button");
const videoFile = document.querySelector("#video-file");
const statusPanel = document.querySelector("#status-panel");
const errorPanel = document.querySelector("#error-panel");
const resultPanel = document.querySelector("#result-panel");
const progress = document.querySelector("#task-progress");
const statusText = document.querySelector("#status-text");
const resultGrid = document.querySelector("#result-grid");
const mediaViewer = document.querySelector("#media-viewer");
const qualityRow = document.querySelector("#quality-row");
const qualityOptions = document.querySelector("#quality-options");
const selectedQuality = document.querySelector("#selected-quality");
const qualityDownload = document.querySelector("#quality-download");
const videoDownload = document.querySelector("#video-download");
const coverDownload = document.querySelector("#cover-download");

let currentJobId = null;

const states = {
  queued: [10, "任务已创建"],
  parsing: [30, "正在解析视频信息"],
  downloading: [65, "正在下载可用媒体"],
  merging: [85, "正在合并音视频"],
};

function setBusy(busy) {
  parseButton.disabled = busy;
  uploadButton.disabled = busy;
}

function showError(message) {
  statusPanel.hidden = true;
  resultPanel.hidden = true;
  errorPanel.hidden = false;
  document.querySelector("#error-text").textContent = message;
  setBusy(false);
}

function renderMetadata(job) {
  const platformNames = {douyin: "抖音", bilibili: "B 站", upload: "本地视频"};
  document.querySelector("#platform-label").textContent = platformNames[job.platform] || "视频";
  document.querySelector("#video-title").textContent = job.title || "未命名视频";
  document.querySelector("#video-author").textContent = job.author || "-";
  document.querySelector("#video-duration").textContent = job.duration
    ? `${Math.round(job.duration)} 秒`
    : "-";
}

function renderQualityOptions(job) {
  const values = job.qualities.length ? job.qualities.map(String) : ["best"];
  qualityOptions.replaceChildren();
  values.forEach((value, index) => {
    const label = document.createElement("label");
    label.className = "quality-option";
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "quality";
    radio.value = value;
    radio.checked = index === 0;
    const text = document.createElement("span");
    text.textContent = value === "best" ? "平台默认" : `${value}p`;
    label.append(radio, text);
    qualityOptions.append(label);
  });
}

function showReady(job) {
  currentJobId = job.id;
  statusPanel.hidden = true;
  errorPanel.hidden = true;
  resultPanel.hidden = false;
  resultGrid.classList.add("selection-only");
  mediaViewer.hidden = true;
  qualityRow.hidden = false;
  selectedQuality.hidden = true;
  qualityDownload.hidden = false;
  qualityDownload.disabled = false;
  videoDownload.hidden = true;
  coverDownload.hidden = true;
  renderMetadata(job);
  renderQualityOptions(job);
  setBusy(false);
}

function showCompleted(job) {
  statusPanel.hidden = true;
  errorPanel.hidden = true;
  resultPanel.hidden = false;
  resultGrid.classList.remove("selection-only");
  renderMetadata(job);
  qualityDownload.hidden = true;
  qualityOptions.replaceChildren();
  qualityRow.hidden = job.platform === "upload";
  selectedQuality.hidden = job.platform === "upload";
  if (job.platform !== "upload") {
    selectedQuality.textContent = job.selected_quality && job.selected_quality !== "best"
      ? `${job.selected_quality}p`
      : "平台默认";
  }

  mediaViewer.hidden = false;
  const video = document.querySelector("#video-preview");
  video.src = job.video_url;
  video.load();

  videoDownload.hidden = false;
  videoDownload.href = job.video_url;
  coverDownload.hidden = !job.cover_url;
  if (job.cover_url) coverDownload.href = job.cover_url;
  setBusy(false);
}

function showQualityError(message) {
  statusPanel.hidden = true;
  errorPanel.hidden = false;
  resultPanel.hidden = false;
  document.querySelector("#error-text").textContent = message;
  qualityDownload.disabled = false;
  document.querySelectorAll('input[name="quality"]').forEach((radio) => {
    radio.disabled = false;
  });
}

async function startSelectedDownload() {
  const selected = document.querySelector('input[name="quality"]:checked');
  if (!selected || !currentJobId) return showQualityError("请选择清晰度");
  const radios = document.querySelectorAll('input[name="quality"]');
  qualityDownload.disabled = true;
  radios.forEach((radio) => { radio.disabled = true; });
  errorPanel.hidden = true;
  try {
    const response = await fetch(`/api/jobs/${currentJobId}/download`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({quality: selected.value}),
    });
    const payload = await response.json();
    if (!response.ok) return showQualityError(payload.detail || "无法开始下载");
    statusPanel.hidden = false;
    progress.value = 65;
    statusText.textContent = "正在下载所选画质";
    await poll(currentJobId);
  } catch (_error) {
    showQualityError("无法连接服务器，请稍后重试");
  }
}

async function poll(jobId) {
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    if (!response.ok) return showError("任务状态读取失败");
    const job = await response.json();
    if (job.status === "ready") return showReady(job);
    if (job.status === "completed") return showCompleted(job);
    if (job.status === "failed") return showError(job.error_message || "解析失败");
    const [value, label] = states[job.status] || states.queued;
    progress.value = value;
    statusText.textContent = label;
    window.setTimeout(() => poll(jobId), 1000);
  } catch (_error) {
    showError("无法读取任务状态，请稍后重试");
  }
}

parseButton.addEventListener("click", async () => {
  const inputText = sourceInput.value.trim();
  if (!inputText) return showError("请粘贴视频链接或分享文案");
  setBusy(true);
  errorPanel.hidden = true;
  resultPanel.hidden = true;
  statusPanel.hidden = false;
  progress.value = 5;
  statusText.textContent = "正在创建任务";
  try {
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({input_text: inputText}),
    });
    const payload = await response.json();
    if (!response.ok) return showError(payload.detail || "链接无法识别");
    await poll(payload.id);
  } catch (_error) {
    showError("无法连接服务器，请稍后重试");
  }
});

uploadButton.addEventListener("click", async () => {
  const file = videoFile.files[0];
  if (!file) return showError("请选择本地视频文件");
  setBusy(true);
  errorPanel.hidden = true;
  resultPanel.hidden = true;
  statusPanel.hidden = false;
  progress.value = 30;
  statusText.textContent = "正在上传视频";
  const body = new FormData();
  body.append("file", file);
  try {
    const response = await fetch("/api/uploads", {method: "POST", body});
    const payload = await response.json();
    if (!response.ok) return showError(payload.detail || "上传失败");
    showCompleted(payload);
  } catch (_error) {
    showError("无法连接服务器，请稍后重试");
  }
});

qualityDownload.addEventListener("click", startSelectedDownload);
