
const camera = document.getElementById("camera");
const canvas = document.getElementById("canvas");

const startButton = document.getElementById("startCamera");
const captureButton = document.getElementById("capturePhoto");
const stopButton = document.getElementById("stopCamera");

const placeholder = document.getElementById("cameraPlaceholder");
const cameraMessage = document.getElementById("cameraMessage");

const documentInput = document.getElementById("document");
const capturedPhoto = document.getElementById("capturedPhoto");

const filePreview = document.getElementById("filePreview");
const previewContent = document.getElementById("previewContent");
const fileName = document.getElementById("fileName");



async function openCamera() {
    try {
        cameraStream = await navigator.mediaDevices.getUserMedia({
            audio: false,
            video: {
                facingMode: { ideal: "environment" }
            }
        });

        camera.srcObject = cameraStream;
        camera.style.display = "block";
        placeholder.style.display = "none";

        startButton.disabled = true;
        captureButton.disabled = false;
        stopButton.disabled = false;

        cameraMessage.textContent = "Camera is ready. Capture your answer sheet.";

    } catch (error) {
        cameraMessage.textContent =
            "Camera unavailable or permission denied. Please upload an image instead.";
    }
}

function closeCamera() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }

    camera.srcObject = null;
    camera.style.display = "none";
    placeholder.style.display = "block";

    startButton.disabled = false;
    captureButton.disabled = true;
    stopButton.disabled = true;

    cameraMessage.textContent = "Camera closed.";
}

function captureImage() {
    if (!cameraStream || !camera.videoWidth) return;

    canvas.width = camera.videoWidth;
    canvas.height = camera.videoHeight;

    const context = canvas.getContext("2d");
    context.drawImage(camera, 0, 0);

    const imageData = canvas.toDataURL("image/jpeg", 0.92);

    capturedPhoto.value = imageData;

    documentInput.value = "";
    showPreview(imageData, "Captured answer sheet.jpg", "image");

    closeCamera();
    cameraMessage.textContent = "Photo captured successfully.";
}

function showPreview(source, name, type) {
    if (previewURL) {
        URL.revokeObjectURL(previewURL);
        previewURL = null;
    }

    previewContent.innerHTML = "";

    if (type === "image") {
        const image = document.createElement("img");
        image.src = source;
        image.alt = "Answer sheet preview";
        previewContent.appendChild(image);
    } else if (type === "pdf") {
        const frame = document.createElement("iframe");
        frame.src = source;
        frame.title = "PDF preview";
        previewContent.appendChild(frame);
    }

    fileName.textContent = name;
    filePreview.hidden = false;
}

documentInput.addEventListener("change", () => {
    const file = documentInput.files[0];

    if (!file) return;

    if (file.size > 15 * 1024 * 1024) {
        alert("File size must be below 15 MB.");
        documentInput.value = "";
        return;
    }

    if (capturedPhoto.value) {
        capturedPhoto.value = "";
    }

    const type = file.type === "application/pdf" ? "pdf" : "image";

    if (!["application/pdf", "image/jpeg", "image/png"].includes(file.type)) {
        alert("Please select a JPG, PNG or PDF file.");
        documentInput.value = "";
        return;
    }

    previewURL = URL.createObjectURL(file);
    showPreview(previewURL, file.name, type);
});

document.getElementById("removeFile").addEventListener("click", () => {
    documentInput.value = "";
    capturedPhoto.value = "";
    filePreview.hidden = true;
    previewContent.innerHTML = "";

    if (previewURL) {
        URL.revokeObjectURL(previewURL);
        previewURL = null;
    }
});

startButton.addEventListener("click", openCamera);
captureButton.addEventListener("click", captureImage);
stopButton.addEventListener("click", closeCamera);

window.addEventListener("beforeunload", closeCamera);
