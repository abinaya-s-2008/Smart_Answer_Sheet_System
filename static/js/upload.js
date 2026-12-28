
const documentInput = document.getElementById("document");
const filePreview = document.getElementById("filePreview");
const previewContent = document.getElementById("previewContent");
const fileName = document.getElementById("fileName");
const removeFile = document.getElementById("removeFile");

documentInput.addEventListener("change", function () {

    const file = this.files[0];

    if (!file) return;

    const allowedTypes = [
        "image/jpeg",
        "image/png",
        "application/pdf"
    ];

    if (!allowedTypes.includes(file.type)) {
        alert("Please select a JPG, PNG or PDF file.");
        this.value = "";
        return;
    }

    fileName.textContent = file.name;
    previewContent.innerHTML = "";

    if (file.type.startsWith("image/")) {

        const image = document.createElement("img");

        image.src = URL.createObjectURL(file);
        image.style.maxWidth = "100%";
        image.style.maxHeight = "250px";

        previewContent.appendChild(image);

    } else {

        const pdfMessage = document.createElement("p");

        pdfMessage.textContent = "PDF document selected";

        previewContent.appendChild(pdfMessage);

    }

    filePreview.hidden = false;

});


removeFile.addEventListener("click", function () {

    documentInput.value = "";
    previewContent.innerHTML = "";
    fileName.textContent = "";

    filePreview.hidden = true;

});
