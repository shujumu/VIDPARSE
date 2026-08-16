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
const audioExtract = document.querySelector("#audio-extract");
const audioDownload = document.querySelector("#audio-download");
const transcribeButton = document.querySelector("#transcribe-button");
const transcriptPanel = document.querySelector("#transcript-panel");
const transcriptOutput = document.querySelector("#transcript-output");
const transcriptDownload = document.querySelector("#transcript-download");
const srtDownload = document.querySelector("#srt-download");
const copyTranscript = document.querySelector("#copy-transcript");
const deleteJob = document.querySelector("#delete-job");
const audioError = document.querySelector("#audio-error");
const transcriptionError = document.querySelector("#transcription-error");
const historyList = document.querySelector("#history-list");
const errorText = document.querySelector("#error-text");
const cookieStatus = document.querySelector("#cookie-status");
const cookieImport = document.querySelector("#cookie-import");
const cookieDelete = document.querySelector("#cookie-delete");
const cookieFile = document.querySelector("#cookie-file");
const cookieErrorActions = document.querySelector("#cookie-error-actions");
const cookieErrorImport = document.querySelector("#cookie-error-import");

let currentJobId = null;
let retryAfterCookieImport = false;
let cookieManagementEditable = false;

const states = {
  queued: [10, "任务已创建"],
  parsing: [30, "正在解析视频信息"],
  downloading: [65, "正在下载可用媒体"],
  processing_audio: [70, "正在提取音频"],
  transcribing: [80, "正在识别语音文案"],
  merging: [85, "正在合并音视频"],
};

function setBusy(busy) {
  parseButton.disabled = busy;
  uploadButton.disabled = busy;
}

function showError(message, offerCookieImport = false) {
  statusPanel.hidden = true;
  resultPanel.hidden = true;
  errorPanel.hidden = false;
  errorText.textContent = message;
  cookieErrorActions.hidden = !offerCookieImport || !cookieManagementEditable;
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
  document.querySelector("#video-description").textContent = job.description || "-";
  document.querySelector("#video-tags").textContent = job.tags?.length
    ? job.tags.join(" · ")
    : "-";
}

function renderAuxiliaryActions(job) {
  const canProcess = ["ready", "completed"].includes(job.status);
  audioExtract.hidden = !canProcess || Boolean(job.audio_url);
  audioExtract.textContent = job.audio_error ? "重试提取音频" : "提取音频";
  audioDownload.hidden = !job.audio_url;
  if (job.audio_url) audioDownload.href = job.audio_url;
  transcribeButton.hidden = !canProcess || (Boolean(job.transcript) && !job.transcription_error);
  transcribeButton.textContent = job.transcription_error ? "重试提取文案" : "提取语音文案";
  audioError.hidden = !job.audio_error;
  audioError.textContent = job.audio_error || "";
  transcriptionError.hidden = !job.transcription_error;
  transcriptionError.textContent = job.transcription_error || "";
  transcriptPanel.hidden = !job.transcript;
  transcriptOutput.value = job.transcript || "";
  if (job.transcript_url) transcriptDownload.href = job.transcript_url;
  srtDownload.hidden = !job.srt_url;
  if (job.srt_url) srtDownload.href = job.srt_url;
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
  renderAuxiliaryActions(job);
  setBusy(false);
}

function showCompleted(job) {
  currentJobId = job.id;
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
  renderAuxiliaryActions(job);
  setBusy(false);
}

function showActionError(message) {
  statusPanel.hidden = true;
  errorPanel.hidden = false;
  resultPanel.hidden = false;
  errorText.textContent = message;
  cookieErrorActions.hidden = true;
}

function showQualityError(message) {
  statusPanel.hidden = true;
  errorPanel.hidden = false;
  resultPanel.hidden = false;
  errorText.textContent = message;
  cookieErrorActions.hidden = true;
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

async function startJobAction(path, progressValue, label) {
  if (!currentJobId) return showError("请先解析视频链接");
  audioExtract.disabled = true;
  transcribeButton.disabled = true;
  errorPanel.hidden = true;
  statusPanel.hidden = false;
  progress.value = progressValue;
  statusText.textContent = label;
  try {
    const response = await fetch(`/api/jobs/${currentJobId}/${path}`, {method: "POST"});
    const payload = await response.json();
    if (!response.ok) return showActionError(payload.detail || "任务无法开始");
    await poll(currentJobId);
  } catch (_error) {
    showActionError("无法连接服务器，请稍后重试");
  } finally {
    audioExtract.disabled = false;
    transcribeButton.disabled = false;
  }
}

async function poll(jobId) {
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    if (!response.ok) return showError("任务状态读取失败");
    const job = await response.json();
    if (job.status === "ready") {
      showReady(job);
      return loadHistory();
    }
    if (job.status === "completed") {
      showCompleted(job);
      return loadHistory();
    }
    if (job.status === "failed") {
      return showError(
        job.error_message || "解析失败",
        job.platform === "douyin" && job.error_code === "LOGIN_REQUIRED",
      );
    }
    const [value, label] = states[job.status] || states.queued;
    progress.value = value;
    statusText.textContent = label;
    window.setTimeout(() => poll(jobId), 1000);
  } catch (_error) {
    showError("无法读取任务状态，请稍后重试");
  }
}

async function startParse() {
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
}

parseButton.addEventListener("click", startParse);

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
    await loadHistory();
  } catch (_error) {
    showError("无法连接服务器，请稍后重试");
  }
});

qualityDownload.addEventListener("click", startSelectedDownload);
audioExtract.addEventListener("click", () => startJobAction("audio", 70, "正在提取音频"));
transcribeButton.addEventListener("click", () => startJobAction("transcribe", 80, "正在识别语音文案"));

function showStoredJob(job) {
  if (job.status === "ready") return showReady(job);
  if (job.status === "completed") return showCompleted(job);
  if (job.status === "failed") {
    return showError(
      job.error_message || "任务失败",
      job.platform === "douyin" && job.error_code === "LOGIN_REQUIRED",
    );
  }
  statusPanel.hidden = false;
  resultPanel.hidden = true;
  const [value, label] = states[job.status] || states.queued;
  progress.value = value;
  statusText.textContent = label;
  poll(job.id);
}

function renderHistory(jobs) {
  historyList.replaceChildren();
  if (!jobs.length) {
    const empty = document.createElement("p");
    empty.className = "empty-history";
    empty.textContent = "暂无任务";
    historyList.append(empty);
    return;
  }
  jobs.forEach((job) => {
    const row = document.createElement("div");
    row.className = "history-item";
    const open = document.createElement("button");
    open.type = "button";
    open.className = "history-open";
    open.dataset.jobId = job.id;
    const title = document.createElement("strong");
    title.textContent = job.title || "未命名视频";
    const meta = document.createElement("span");
    meta.textContent = `${job.platform === "upload" ? "本地视频" : job.platform === "douyin" ? "抖音" : "B 站"} · ${new Date(job.created_at).toLocaleString()}`;
    open.append(title, meta);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "history-delete";
    remove.dataset.deleteJobId = job.id;
    remove.textContent = "删除";
    row.append(open, remove);
    historyList.append(row);
  });
}

async function loadHistory() {
  try {
    const response = await fetch("/api/jobs");
    if (response.ok) renderHistory(await response.json());
  } catch (_error) {
    // 历史读取失败不影响当前解析流程。
  }
}

async function deleteJobById(jobId) {
  if (!window.confirm("确定删除这个任务及其下载文件吗？")) return;
  const response = await fetch(`/api/jobs/${jobId}`, {method: "DELETE"});
  if (!response.ok) {
    const payload = await response.json();
    return showActionError(payload.detail || "删除失败");
  }
  if (currentJobId === jobId) {
    currentJobId = null;
    resultPanel.hidden = true;
    errorPanel.hidden = true;
    statusPanel.hidden = true;
  }
  await loadHistory();
}

historyList.addEventListener("click", async (event) => {
  const deleteButton = event.target.closest("[data-delete-job-id]");
  if (deleteButton) return deleteJobById(deleteButton.dataset.deleteJobId);
  const openButton = event.target.closest("[data-job-id]");
  if (!openButton) return;
  const response = await fetch(`/api/jobs/${openButton.dataset.jobId}`);
  if (!response.ok) return showError("任务已不存在");
  showStoredJob(await response.json());
});

deleteJob.addEventListener("click", () => {
  if (currentJobId) deleteJobById(currentJobId);
});

copyTranscript.addEventListener("click", async () => {
  await navigator.clipboard.writeText(transcriptOutput.value);
  copyTranscript.textContent = "已复制";
  window.setTimeout(() => { copyTranscript.textContent = "复制全文"; }, 1200);
});

async function loadCookieStatus() {
  try {
    const response = await fetch("/api/settings/douyin-cookies");
    if (!response.ok) return;
    const state = await response.json();
    cookieManagementEditable = state.editable;
    cookieStatus.textContent = state.configured
      ? (state.editable ? "已配置" : "由启动配置管理")
      : "未配置";
    cookieImport.hidden = !state.editable;
    cookieDelete.hidden = !state.configured || !state.editable;
  } catch (_error) {
    cookieManagementEditable = false;
    cookieImport.hidden = true;
    cookieDelete.hidden = true;
    cookieStatus.textContent = "状态读取失败";
  }
}

async function importCookies(file, retry) {
  const body = new FormData();
  body.append("file", file);
  try {
    const response = await fetch("/api/settings/douyin-cookies", {
      method: "POST",
      headers: {"X-VIDPARSE-Request": "local-ui"},
      body,
    });
    const payload = await response.json();
    if (!response.ok) return showError(payload.detail || "Cookie 导入失败", retry);
    await loadCookieStatus();
    if (retry) await startParse();
  } catch (_error) {
    showError("无法连接服务器，请稍后重试", retry);
  }
}

cookieImport.addEventListener("click", () => {
  retryAfterCookieImport = false;
  cookieFile.click();
});

cookieErrorImport.addEventListener("click", () => {
  retryAfterCookieImport = true;
  cookieFile.click();
});

cookieFile.addEventListener("change", async () => {
  const file = cookieFile.files[0];
  const retry = retryAfterCookieImport;
  retryAfterCookieImport = false;
  cookieFile.value = "";
  if (file) await importCookies(file, retry);
});

cookieDelete.addEventListener("click", async () => {
  if (!window.confirm("确定删除本机保存的抖音 Cookie 吗？")) return;
  try {
    const response = await fetch("/api/settings/douyin-cookies", {
      method: "DELETE",
      headers: {"X-VIDPARSE-Request": "local-ui"},
    });
    if (!response.ok) {
      const payload = await response.json();
      return showError(payload.detail || "Cookie 删除失败");
    }
    await loadCookieStatus();
  } catch (_error) {
    showError("无法连接服务器，请稍后重试");
  }
});

loadHistory();
loadCookieStatus();
