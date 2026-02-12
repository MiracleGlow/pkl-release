// profil.js

document.addEventListener('DOMContentLoaded', function() {
    
    const btnEdit = document.getElementById('btnEditProfile');
    const btnCancel = document.getElementById('btnCancelEdit');
    const saveAction = document.getElementById('saveAction');
    const form = document.getElementById('profileForm');
    const inputs = form.querySelectorAll('input[name], textarea[name]'); // Hanya pilih input yang punya 'name'
    const btnEditAvatar = document.querySelector('.btn-edit-avatar');
    
    // Store original values to revert if user cancels
    let originalData = new Map();

    // 1. Masuk Mode Edit
    btnEdit.addEventListener('click', function() {
        form.classList.add('editing');
        saveAction.classList.remove('d-none');
        saveAction.classList.add('d-flex');
        btnEdit.style.display = 'none';
        btnEditAvatar.classList.remove('d-none'); // Tampilkan tombol edit avatar

        inputs.forEach(input => {
            // Simpan nilai awal
            originalData.set(input, input.value);
            
            input.removeAttribute('readonly');
            input.classList.remove('form-control-plaintext');
            input.classList.add('form-control'); 
        });

        // Fokus ke input pertama yang bisa diedit
        inputs[0].focus();
    });

    // 2. Batal Edit
    btnCancel.addEventListener('click', function() {
        // Kembalikan nilai asli dari Map
        inputs.forEach(input => {
            input.value = originalData.get(input);
        });

        // Reset preview gambar jika user memilih file baru tapi batal
        avatarInput.value = ''; // Hapus file yang dipilih
        avatarImg.src = document.querySelector('.profile-img').src; // Kembalikan ke src awal (dari DB)
        
        resetFormStyle();
    });
    
    // Karena kita pakai form submission biasa, event listener 'submit' tidak perlu diubah,
    // browser akan menanganinya. Fungsi resetFormStyle() akan dipanggil setelah halaman di-reload.
    // Kode submit AJAX yang lama bisa dihapus.

    function resetFormStyle() {
        form.classList.remove('editing');
        saveAction.classList.remove('d-flex');
        saveAction.classList.add('d-none');
        btnEdit.style.display = 'inline-block';
        btnEditAvatar.classList.add('d-none'); // Sembunyikan lagi tombol edit avatar

        inputs.forEach(input => {
            input.setAttribute('readonly', true);
            input.classList.add('form-control-plaintext');
            input.classList.remove('form-control');
        });
    }

    // 3. Preview Foto
    const avatarInput = document.getElementById('avatarUpload');
    const avatarImg = document.getElementById('avatarPreview');

    avatarInput.addEventListener('change', function(e) {
        if (e.target.files && e.target.files[0]) {
            const reader = new FileReader();
            reader.onload = function(event) {
                avatarImg.src = event.target.result;
            }
            reader.readAsDataURL(e.target.files[0]);
        }
    });
});