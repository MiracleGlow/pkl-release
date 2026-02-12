// === Pengaturan Organisasi JS ===

document.addEventListener('DOMContentLoaded', function () {

    // --- Live Preview: Nama Organisasi ---
    const inputOrgName = document.getElementById('inputOrgName');
    const previewOrgName = document.getElementById('previewOrgName');

    if (inputOrgName && previewOrgName) {
        inputOrgName.addEventListener('input', function () {
            previewOrgName.textContent = this.value || 'Nama Organisasi';
        });
    }

    // --- Drag & Drop Upload Zone ---
    const uploadZone = document.getElementById('uploadZone');

    if (uploadZone) {
        ['dragenter', 'dragover'].forEach(evt => {
            uploadZone.addEventListener(evt, function (e) {
                e.preventDefault();
                e.stopPropagation();
                uploadZone.classList.add('drag-over');
            });
        });

        ['dragleave', 'drop'].forEach(evt => {
            uploadZone.addEventListener(evt, function (e) {
                e.preventDefault();
                e.stopPropagation();
                uploadZone.classList.remove('drag-over');
            });
        });

        uploadZone.addEventListener('drop', function (e) {
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                const fileInput = document.getElementById('fileInput');
                fileInput.files = files;
                handleFileSelect(fileInput);
            }
        });
    }
});

// --- Handle File Select ---
function handleFileSelect(input) {
    const file = input.files[0];
    const uploadZoneContent = document.getElementById('uploadZoneContent');
    const uploadPreview = document.getElementById('uploadPreview');
    const uploadPreviewImg = document.getElementById('uploadPreviewImg');
    const uploadFileName = document.getElementById('uploadFileName');
    const uploadFileSize = document.getElementById('uploadFileSize');
    const btnUploadLogo = document.getElementById('btnUploadLogo');

    if (!file) {
        clearFileInput();
        return;
    }

    // Validate file type
    const allowedTypes = ['image/png', 'image/jpeg', 'image/jpg', 'image/gif'];
    if (!allowedTypes.includes(file.type)) {
        alert('Format file tidak didukung. Gunakan PNG, JPG, JPEG, atau GIF.');
        clearFileInput();
        return;
    }

    // Validate file size (max 2MB)
    if (file.size > 2 * 1024 * 1024) {
        alert('Ukuran file terlalu besar. Maksimal 2MB.');
        clearFileInput();
        return;
    }

    // Show preview
    const reader = new FileReader();
    reader.onload = function (e) {
        uploadPreviewImg.src = e.target.result;
        uploadFileName.textContent = file.name;
        uploadFileSize.textContent = formatFileSize(file.size);

        uploadZoneContent.classList.add('d-none');
        uploadPreview.classList.remove('d-none');
        btnUploadLogo.disabled = false;
    };
    reader.readAsDataURL(file);
}

// --- Clear File Input ---
function clearFileInput() {
    const fileInput = document.getElementById('fileInput');
    const uploadZoneContent = document.getElementById('uploadZoneContent');
    const uploadPreview = document.getElementById('uploadPreview');
    const btnUploadLogo = document.getElementById('btnUploadLogo');

    fileInput.value = '';
    uploadZoneContent.classList.remove('d-none');
    uploadPreview.classList.add('d-none');
    btnUploadLogo.disabled = true;
}

// --- Format File Size ---
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}
