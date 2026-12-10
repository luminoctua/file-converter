"use strict";

const CATEGORY_LABELS = {
  image: "Images",
  video: "Video & GIF",
  audio: "Audio",
  vector: "Vector & layered",
};
const CATEGORY_ORDER = ["image", "video", "audio", "vector"];
const FORMAT_LABELS = {
  ai: "AI (.ai)",
  aac: "AAC",
  bmp: "BMP",
  flac: "FLAC",
  gif: "GIF",
  jpg: "JPEG",
  m4a: "M4A",
  mkv: "MKV",
  mov: "MOV",
  mp3: "MP3",
  mp4: "MP4",
  ogg: "OGG",
  opus: "Opus",
  pdf: "PDF",
  png: "PNG",
  psd: "PSD",
  svg: "SVG",
  tiff: "TIFF",
  wav: "WAV",
  webm: "WebM",
  wma: "WMA",
};
const FORMAT_OPTIONS = {
  image: ["bmp", "jpg", "png", "tiff", "webp"],
  video: ["gif", "mkv", "mov", "mp4", "webm", "aac", "flac", "m4a", "mp3", "ogg", "opus", "wav"],
  audio: ["aac", "flac", "m4a", "mp3", "ogg", "opus", "wav"],
  vector: ["ai", "jpg", "pdf", "png", "psd", "svg", "tiff"],
};

const input = document.querySelector("#file-input");
const dropZone = document.querySelector("#drop-zone");
const filesArea = document.querySelector("#files-area");
const groupsElement = document.querySelector("#media-groups");
const convertButton = document.querySelector("#convert-button");
const progressArea = document.querySelector("#progress-area");
const progressBar = document.querySelector("#progress-bar");
const progressStatus = document.querySelector("#progress-status");
const progressCount = document.querySelector("#progress-count");
const resultsElement = document.querySelector("#conversion-results");
const downloadButton = document.querySelector("#download-button");

let files = [];
let currentJob = null;
let successfulFiles = [];
let pollTimer = null;
let busy = false;
let nextFileId = 1;

const sizeText = (bytes) => {
  if (!Number.isFinite(bytes)) return "";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(unitIndex ? 1 : 0)} ${units[unitIndex]}`;
};

function clearConversionResult() {
  currentJob = null;
  successfulFiles = [];
  progressArea.hidden = true;
  progressBar.value = 0;
  progressCount.textContent = "0 / 0";
  progressStatus.textContent = "Preparing conversion…";
  resultsElement.replaceChildren();
  downloadButton.hidden = true;
}

function categoryFor(file) {
  const suffix = file.name.split(".").pop().toLowerCase();
  const extensions = {
    image: ["bmp", "jpeg", "jpg", "png", "tif", "tiff", "webp"],
    video: ["3gp", "avi", "flv", "gif", "m2ts", "m4v", "mkv", "mov", "mp4", "mpeg", "mpg", "mts", "ts", "webm", "wmv"],
    audio: ["aac", "flac", "m4a", "mp3", "ogg", "opus", "wav", "wma"],
    vector: ["afdesign", "afphoto", "ai", "clip", "csp", "eps", "pdf", "psd", "sketch", "svg", "xcf"],
  };
  return Object.keys(extensions).find((key) => extensions[key].includes(suffix)) || null;
}

function allowedFormats(file) {
  const suffix = file.name.split(".").pop().toLowerCase();
  if (file.category === "image") return FORMAT_OPTIONS.image;
  if (file.category === "video") {
    const outputs = FORMAT_OPTIONS.video.filter((format) => format !== "wma");
    return suffix === "gif" ? outputs.filter((format) => !["aac", "flac", "m4a", "mp3", "ogg", "opus", "wav"].includes(format)) : outputs;
  }
  if (file.category === "audio") return FORMAT_OPTIONS.audio;
  if (["ai", "eps", "pdf", "svg"].includes(suffix)) {
    return FORMAT_OPTIONS.vector.filter((format) => format !== "psd" || suffix === "svg");
  }
  if (suffix === "psd") return ["ai", "jpg", "png", "tiff"];
  return [];
}

function createFileRecord(file) {
  const category = categoryFor(file);
  return {
    id: nextFileId++,
    file,
    category,
    formats: category ? allowedFormats({ name: file.name, category }) : [],
    target: "",
    dimensions: null,
  };
}

function appendFiles(fileList) {
  const existing = new Set(files.map((entry) => `${entry.file.name}:${entry.file.size}:${entry.file.lastModified}`));
  const previousCount = files.length;
  for (const file of fileList) {
    const key = `${file.name}:${file.size}:${file.lastModified}`;
    if (existing.has(key)) continue;
    existing.add(key);
    files.push(createFileRecord(file));
  }
  if (files.length !== previousCount) clearConversionResult();
  renderGroups();
}

function makeOption(value, label) {
  const option = document.createElement("option");
  option.value = value;
  option.textContent = label;
  return option;
}

function commonFormats(items) {
  if (!items.length) return [];
  return FORMAT_OPTIONS[items[0].category].filter((format) =>
    items.every((item) => item.formats.includes(format)),
  );
}

async function getAspectRatio(item) {
  try {
    if (item.category === "image") {
      const bitmap = await createImageBitmap(item.file);
      const ratio = bitmap.width / bitmap.height;
      bitmap.close();
      return ratio;
    }
    if (item.category === "video") {
      const objectUrl = URL.createObjectURL(item.file);
      const video = document.createElement("video");
      video.preload = "metadata";
      video.src = objectUrl;
      const ratio = await new Promise((resolve) => {
        video.onloadedmetadata = () => resolve(video.videoWidth / video.videoHeight);
        video.onerror = () => resolve(null);
      });
      URL.revokeObjectURL(objectUrl);
      return ratio;
    }
  } catch {
    return null;
  }
  return null;
}

function dimensionsSetting(items) {
  const wrapper = document.createElement("label");
  wrapper.className = "setting";
  wrapper.textContent = "Dimensions (px)";
  const controls = document.createElement("span");
  controls.className = "dimension-control";
  const width = document.createElement("input");
  const height = document.createElement("input");
  width.type = height.type = "number";
  width.min = height.min = "1";
  width.step = height.step = "1";
  width.inputMode = height.inputMode = "numeric";
  width.placeholder = "Width";
  height.placeholder = "Height";
  width.setAttribute("aria-label", `${CATEGORY_LABELS[items[0].category]} output width in pixels`);
  height.setAttribute("aria-label", `${CATEGORY_LABELS[items[0].category]} output height in pixels`);
  const separator = document.createElement("span");
  separator.className = "dimension-separator";
  separator.textContent = "×";
  controls.append(width, separator, height);
  wrapper.append(controls);
  const ratioPromise = items[0].dimensions
    ? Promise.resolve(items[0].dimensions)
    : getAspectRatio(items[0]).then((ratio) => {
      items[0].dimensions = ratio;
      return ratio;
    });
  const updateOther = (source, target, dimension) => {
    const value = Number(source.value);
    if (!value) {
      target.value = "";
      return;
    }
    ratioPromise.then((ratio) => {
      if (!ratio) return;
      target.value = String(Math.max(1, Math.round(dimension === "width" ? value / ratio : value * ratio)));
    });
  };
  width.addEventListener("input", () => updateOther(width, height, "width"));
  height.addEventListener("input", () => updateOther(height, width, "height"));
  return { wrapper, width, height };
}

function addAdvancedSettings(details, category, items) {
  const advanced = document.createElement("details");
  advanced.className = "advanced";
  const summary = document.createElement("summary");
  summary.textContent = "Advanced options";
  advanced.append(summary);
  const grid = document.createElement("div");
  grid.className = "advanced-grid";

  if (category === "image" || category === "video") {
    const dimensions = dimensionsSetting(items);
    grid.append(dimensions.wrapper);
    advanced.dataset.width = "";
    advanced.dataset.height = "";
    dimensions.width.addEventListener("input", () => {
      advanced.dataset.width = dimensions.width.value;
      advanced.dataset.height = dimensions.height.value;
    });
    dimensions.height.addEventListener("input", () => {
      advanced.dataset.width = dimensions.width.value;
      advanced.dataset.height = dimensions.height.value;
    });
  }

  if (category === "video") {
    grid.append(
      numberSetting("Frame rate (FPS)", "fps", { min: 1, max: 240, step: 0.1, placeholder: "Source" }, advanced),
      numberSetting("Speed multiplier", "speed", { min: 0.05, max: 100, step: 0.05, value: "1" }, advanced),
    );
  } else if (category === "image") {
    const optimize = document.createElement("label");
    optimize.className = "check-setting";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.addEventListener("change", () => {
      advanced.dataset.optimize = checkbox.checked ? "true" : "false";
      limit.hidden = !checkbox.checked;
    });
    optimize.append(checkbox, document.createTextNode("Optimize under file size"));
    const limit = document.createElement("span");
    limit.className = "size-limit-setting";
    limit.hidden = true;
    const amount = document.createElement("input");
    amount.type = "number";
    amount.min = "0.01";
    amount.step = "any";
    amount.value = "500";
    amount.setAttribute("aria-label", "Maximum image size");
    const unit = document.createElement("select");
    unit.setAttribute("aria-label", "Maximum file size unit");
    unit.append(makeOption("KB", "KB"), makeOption("MB", "MB"));
    amount.addEventListener("input", () => { advanced.dataset.maxSize = amount.value; });
    unit.addEventListener("change", () => { advanced.dataset.sizeUnit = unit.value; });
    limit.append(amount, unit);
    advanced.dataset.optimize = "false";
    advanced.dataset.maxSize = amount.value;
    advanced.dataset.sizeUnit = unit.value;
    grid.append(optimize, limit);
  } else if (category === "vector") {
    grid.append(numberSetting("Rasterization DPI", "dpi", { min: 1, max: 2400, step: 1, value: "300" }, advanced));
  } else if (category === "audio") {
    const wrapper = document.createElement("label");
    wrapper.className = "setting";
    wrapper.textContent = "Sample rate";
    const select = document.createElement("select");
    select.className = "file-target";
    select.append(makeOption("", "Source"));
    for (const rate of ["22050", "32000", "44100", "48000", "96000"]) {
      select.append(makeOption(rate, `${Number(rate).toLocaleString()} Hz`));
    }
    select.addEventListener("change", () => { advanced.dataset.sampleRate = select.value; });
    wrapper.append(select);
    grid.append(wrapper);
  }
  advanced.append(grid);
  details.append(advanced);
}

function numberSetting(labelText, key, attributes, owner) {
  const wrapper = document.createElement("label");
  wrapper.className = "setting";
  wrapper.textContent = labelText;
  const input = document.createElement("input");
  input.type = "number";
  for (const [attribute, value] of Object.entries(attributes)) input.setAttribute(attribute, value);
  owner.dataset[key] = attributes.value || "";
  input.addEventListener("input", () => { owner.dataset[key] = input.value; });
  wrapper.append(input);
  return wrapper;
}

function renderGroups() {
  groupsElement.replaceChildren();
  const grouped = new Map(CATEGORY_ORDER.map((category) => [category, files.filter((item) => item.category === category)]));
  const unsupported = files.filter((item) => !item.category || !item.formats.length);
  for (const category of CATEGORY_ORDER) {
    const items = grouped.get(category);
    if (!items.length) continue;

    const details = document.createElement("details");
    details.className = "media-section";
    details.open = true;
    const summary = document.createElement("summary");
    const title = document.createElement("span");
    title.className = "group-title";
    const chevron = document.createElement("span");
    chevron.className = "chevron";
    chevron.setAttribute("aria-hidden", "true");
    chevron.textContent = "›";
    const heading = document.createElement("span");
    heading.className = "group-name";
    heading.append(
      document.createTextNode(CATEGORY_LABELS[category]),
      Object.assign(document.createElement("span"), {
        className: "group-count",
        textContent: `${items.length} file${items.length === 1 ? "" : "s"}`,
      }),
    );
    title.append(chevron, heading);
    const batch = document.createElement("label");
    batch.className = "batch-control";
    batch.append(document.createTextNode("Set all to"));
    const batchSelect = document.createElement("select");
    batchSelect.append(makeOption("", "Choose format"));
    for (const format of commonFormats(items)) batchSelect.append(makeOption(format, FORMAT_LABELS[format] || format.toUpperCase()));
    batchSelect.disabled = commonFormats(items).length === 0;
    batchSelect.addEventListener("click", (event) => event.stopPropagation());
    batchSelect.addEventListener("change", () => {
      for (const item of items) item.target = batchSelect.value;
      clearConversionResult();
      const selects = details.querySelectorAll(".file-target:not(:disabled)");
      selects.forEach((select, index) => {
        select.value = items.filter((item) => item.formats.length)[index].target;
      });
      updateConvertButton();
    });
    batch.append(batchSelect);
    summary.append(title, batch);
    details.append(summary);

    const list = document.createElement("div");
    list.className = "file-list";
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "file-row";
      const info = document.createElement("div");
      const removeButton = document.createElement("button");
      removeButton.type = "button";
      removeButton.className = "remove-file";
      removeButton.textContent = "×";
      removeButton.dataset.tooltip = "Remove";
      removeButton.title = "Remove";
      removeButton.setAttribute("aria-label", `Remove ${item.file.name}`);
      removeButton.addEventListener("click", () => {
        if (busy) return;
        files = files.filter((entry) => entry.id !== item.id);
        clearConversionResult();
        renderGroups();
      });
      const name = document.createElement("div");
      name.className = "file-name";
      name.textContent = item.file.name;
      const size = document.createElement("span");
      size.className = "file-size";
      size.textContent = sizeText(item.file.size);
      info.append(name, size);
      const controls = document.createElement("div");
      controls.className = "file-controls";
      const outputLabel = document.createElement("label");
      outputLabel.textContent = "Convert to";
      const select = document.createElement("select");
      select.className = "file-target";
      select.setAttribute("aria-label", `Convert ${item.file.name} to`);
      select.append(makeOption("", item.formats.length ? "Choose format" : "No compatible format"));
      for (const format of item.formats) select.append(makeOption(format, FORMAT_LABELS[format] || format.toUpperCase()));
      select.value = item.target;
      select.disabled = item.formats.length === 0;
      select.addEventListener("change", () => {
        item.target = select.value;
        clearConversionResult();
        updateConvertButton();
      });
      outputLabel.append(select);
      controls.append(outputLabel);
      row.append(removeButton, info, controls);
      list.append(row);
    }
    details.append(list);
    addAdvancedSettings(details, category, items);
    groupsElement.append(details);
  }

  const unsupportedNote = document.querySelector("#unsupported-note");
  if (unsupported.length) {
    unsupportedNote.hidden = false;
    unsupportedNote.textContent = `Files without a compatible converter are shown without format choices: ${unsupported.map((item) => item.file.name).join(", ")}.`;
  } else {
    unsupportedNote.hidden = true;
  }
  filesArea.hidden = files.length === 0;
  updateConvertButton();
}

function updateConvertButton() {
  const convertible = files.filter((item) => item.category && item.formats.length);
  convertButton.disabled = busy || convertible.length === 0 || convertible.some((item) => !item.target);
  groupsElement.querySelectorAll(".remove-file").forEach((button) => {
    button.disabled = busy;
  });
}

function collectOptions(category) {
  const section = [...groupsElement.querySelectorAll(".media-section")].find((element) => {
    return element.querySelector(".group-name")?.firstChild?.textContent === CATEGORY_LABELS[category];
  });
  const advanced = section?.querySelector(".advanced");
  if (!advanced) return {};
  const options = {};
  for (const key of ["width", "height", "fps", "speed", "dpi", "sampleRate"]) {
    if (advanced.dataset[key]) options[key] = advanced.dataset[key];
  }
  if (category === "image" && advanced.dataset.optimize === "true") {
    const multiplier = advanced.dataset.sizeUnit === "MB" ? 1024 * 1024 : 1024;
    const bytes = Math.floor(Number(advanced.dataset.maxSize) * multiplier);
    if (!Number.isFinite(bytes) || bytes < 1) throw new Error("Enter a valid image size limit.");
    options.maxBytes = bytes;
  }
  return options;
}

function showResults(job) {
  resultsElement.replaceChildren();
  const successes = job.files.filter((item) => item.ok);
  successfulFiles = successes;
  const failures = job.files.filter((item) => !item.ok);
  const summary = document.createElement("p");
  summary.textContent = failures.length
    ? `Conversion complete: ${successes.length} succeeded, ${failures.length} failed.`
    : "Conversion complete.";
  resultsElement.append(summary);
  for (const failure of failures) {
    const error = document.createElement("p");
    error.className = "result-error";
    error.textContent = `${failure.name}: ${failure.error}`;
    resultsElement.append(error);
  }
  downloadButton.hidden = successes.length === 0;
  downloadButton.textContent = successes.length === 1
    ? "Download converted file"
    : "Download converted files";
  progressStatus.textContent = "Conversion complete";
  progressCount.textContent = `${job.total} / ${job.total}`;
  progressBar.value = 100;
}

async function checkJob() {
  if (!currentJob) return;
  try {
    const response = await fetch(`/api/jobs/${currentJob}`);
    const job = await response.json();
    if (!response.ok) throw new Error(job.error || "Could not read conversion progress.");
    progressBar.value = 25 + (job.total ? (job.completed / job.total) * 75 : 0);
    progressCount.textContent = `${job.completed} / ${job.total}`;
    progressStatus.textContent = job.current ? `Converting ${job.current}` : "Preparing conversion…";
    if (job.state === "complete") {
      clearInterval(pollTimer);
      pollTimer = null;
      busy = false;
      currentJob = job.id;
      convertButton.textContent = "Convert";
      updateConvertButton();
      showResults(job);
    }
  } catch (error) {
    clearInterval(pollTimer);
    pollTimer = null;
    busy = false;
    progressStatus.textContent = error.message;
    convertButton.textContent = "Convert";
    updateConvertButton();
  }
}

function uploadFile(jobId, index, file, onProgress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("PUT", `/api/jobs/${jobId}/files/${index}`);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    });
    request.addEventListener("load", () => {
      let result = {};
      try {
        result = JSON.parse(request.responseText);
      } catch {
        reject(new Error("The server returned an invalid upload response."));
        return;
      }
      if (request.status < 200 || request.status >= 300) {
        reject(new Error(result.error || `Could not upload ${file.name}.`));
        return;
      }
      resolve();
    });
    request.addEventListener("error", () => reject(new Error(`Could not upload ${file.name}.`)));
    request.send(file);
  });
}

async function startConversion() {
  const selected = files.filter((item) => item.category && item.formats.length);
  if (selected.some((item) => !item.target)) return;
  let items;
  try {
    items = selected.map((item) => ({
      name: item.file.name,
      category: item.category,
      target: item.target,
      options: collectOptions(item.category),
    }));
  } catch (error) {
    progressArea.hidden = false;
    resultsElement.textContent = error.message;
    return;
  }

  busy = true;
  updateConvertButton();
  convertButton.textContent = "Converting…";
  progressArea.hidden = false;
  downloadButton.hidden = true;
  resultsElement.replaceChildren();
  progressBar.value = 0;
  successfulFiles = [];
  progressStatus.textContent = "Starting conversion…";
  progressCount.textContent = `0 / ${selected.length}`;
  try {
    const response = await fetch("/api/convert", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ items }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not start conversion.");
    currentJob = result.id;
    for (let index = 0; index < selected.length; index += 1) {
      const item = selected[index];
      progressStatus.textContent = `Uploading ${index + 1}/${selected.length}: ${item.file.name}`;
      progressCount.textContent = `${index} / ${selected.length}`;
      await uploadFile(currentJob, index, item.file, (fraction) => {
        progressBar.value = ((index + fraction) / selected.length) * 25;
      });
      progressCount.textContent = `${index + 1} / ${selected.length}`;
    }
    progressStatus.textContent = "Starting conversion…";
    const startResponse = await fetch(`/api/jobs/${currentJob}/start`, { method: "POST" });
    const startResult = await startResponse.json();
    if (!startResponse.ok) throw new Error(startResult.error || "Could not start conversion.");
    progressBar.value = 25;
    pollTimer = setInterval(checkJob, 650);
    await checkJob();
  } catch (error) {
    busy = false;
    progressStatus.textContent = error.message;
    convertButton.textContent = "Convert";
    updateConvertButton();
  }
}

async function downloadResults() {
  if (!currentJob || successfulFiles.length === 0) return;
  const anchor = document.createElement("a");
  if (successfulFiles.length === 1) {
    anchor.href = `/api/jobs/${currentJob}/files/${successfulFiles[0].index}`;
    anchor.download = successfulFiles[0].name;
  } else {
    anchor.href = `/api/jobs/${currentJob}/download`;
    anchor.download = "converted-files.zip";
  }
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
}

document.querySelector("#browse-button").addEventListener("click", () => input.click());
document.querySelector("#add-files-button").addEventListener("click", () => input.click());
input.addEventListener("change", () => {
  appendFiles(input.files);
  input.value = "";
});
dropZone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropZone.classList.add("is-dragging");
});
dropZone.addEventListener("dragleave", (event) => {
  if (!dropZone.contains(event.relatedTarget)) dropZone.classList.remove("is-dragging");
});
dropZone.addEventListener("drop", (event) => {
  event.preventDefault();
  dropZone.classList.remove("is-dragging");
  appendFiles(event.dataTransfer.files);
});
convertButton.addEventListener("click", startConversion);
downloadButton.addEventListener("click", downloadResults);
