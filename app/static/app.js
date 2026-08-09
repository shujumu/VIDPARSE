const sourceInput = document.querySelector("#source-input");
const parseButton = document.querySelector("#parse-button");
const uploadButton = document.querySelector("#upload-button");
const videoFile = document.querySelector("#video-file");
const statusPanel = document.querySelector("#status-panel");
const errorPanel = document.querySelector("#error-panel");
const resultPanel = document.querySelector("#result-panel");
const progress = document.querySelector("#task-progress");
const statusText = document.querySelector("#status-text");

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

function showResult(job) {
  const platformNames = {douyin: "抖音", bilibili: "B 站", upload: "本地视频"};
  statusPanel.hidden = true;
  errorPanel.hidden = true;
  resultPanel.hidden = false;
  document.querySelector("#platform-label").textContent = platformNames[job.platform] || "视频";
  document.querySelector("#video-title").textContent = job.title || "未命名视频";
  document.querySelector("#video-author").textContent = job.author || "-";
  document.querySelector("#video-duration").textContent = job.duration ? `${Math.round(job.duration)} 秒` : "-";
  document.querySelector("#video-qualities").textContent = job.qualities.length
    ? job.qualities.map((value) => `${value}p`).join("、")
    : "平台默认";

  const video = document.querySelector("#video-preview");
  video.src = job.video_url;
  video.load();

  const videoDownload = document.querySelector("#video-download");
  videoDownload.href = job.video_url;
  const coverDownload = document.querySelector("#cover-download");
  coverDownload.hidden = !job.cover_url;
  if (job.cover_url) coverDownload.href = job.cover_url;
  setBusy(false);
}

async function poll(jobId) {
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    if (!response.ok) return showError("任务状态读取失败");
    const job = await response.json();
    if (job.status === "completed") return showResult(job);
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
    showResult(payload);
  } catch (_error) {
    showError("无法连接服务器，请稍后重试");
  }
});
