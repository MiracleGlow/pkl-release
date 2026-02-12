document.addEventListener('DOMContentLoaded', function () {

    // 1. Inisialisasi Toast Notification
    const toastEl = document.getElementById('settingsToast');
    const toast = new bootstrap.Toast(toastEl);

    // Fungsi helper untuk menampilkan notifikasi sukses
    function showSuccess(msg) {
        toastEl.querySelector('.toast-body').innerHTML = `<i class="bi bi-check-circle-fill me-2"></i> ${msg}`;
        toast.show();
    }

    // 2. Logic Notifikasi Permission
    const notifSwitch = document.getElementById('notifPermissionSwitch');

    // Fungsi untuk mengubah UI Toggle secara aman
    const setSwitch = (isChecked) => {
        if (notifSwitch) notifSwitch.checked = isChecked;
    };

    if (notifSwitch && 'serviceWorker' in navigator && 'PushManager' in window) {

        // A. Cek Status Awal (Async)
        navigator.serviceWorker.ready.then(function (registration) {
            registration.pushManager.getSubscription().then(function (subscription) {
                // Toggle ON hanya jika permission granted DAN ada subscription aktif
                const isSubscribed = !(subscription === null);
                const isGranted = Notification.permission === 'granted';

                if (isGranted && isSubscribed) {
                    setSwitch(true);
                } else {
                    setSwitch(false);
                }
            });
        });

        // B. Handle Perubahan Toggle
        notifSwitch.addEventListener('change', function () {
            if (this.checked) {
                // --- User Mengaktifkan ---

                // 1. Cek Permission
                if (Notification.permission === 'denied') {
                    // Jika diblokir browser
                    this.checked = false;
                    alert("Akses notifikasi telah diblokir. Mohon izinkan melalui pengaturan situs di browser Anda.");
                    return;
                }

                // 2. Request Permission & Subscribe
                // Kita gunakan logika subscribe yang memicu prompt jika status 'default'
                Notification.requestPermission().then(permission => {
                    if (permission === 'granted') {
                        navigator.serviceWorker.ready.then(function (registration) {
                            // Cek opsi manual subscribe atau panggil function global jika ada
                            // Disini kita lakukan manual subscribe flow
                            subscribeUser(registration);
                        });
                    } else {
                        setSwitch(false); // Ditolak user
                    }
                });

            } else {
                // --- User Menonaktifkan ---
                if (confirm("Nonaktifkan notifikasi perangkat ini?")) {
                    unsubscribeUser();
                } else {
                    setSwitch(true); // Cancel
                }
            }
        });
    } else if (notifSwitch) {
        // Fallback jika browser tidak support SW/Push
        setSwitch(false);
        notifSwitch.disabled = true;
    }

    // Helper: Subscribe
    async function subscribeUser(registration) {
        try {
            const response = await fetch('/api/push_key');
            if (!response.ok) throw new Error('Gagal mengambil VAPID key');
            const data = await response.json();

            const convertedVapidKey = urlBase64ToUint8Array(data.publicKey);

            const subscription = await registration.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: convertedVapidKey
            });

            // Kirim ke server
            await fetch('/api/subscribe', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ subscription_info: subscription })
            });

            showSuccess('Notifikasi berhasil diaktifkan!');
            setSwitch(true);

        } catch (err) {
            console.error('Failed to subscribe:', err);
            setSwitch(false);
            alert("Gagal mengaktifkan notifikasi. Pastikan internet lancar atau refresh halaman.");
        }
    }

    // Helper: Unsubscribe
    function unsubscribeUser() {
        navigator.serviceWorker.ready.then(function (registration) {
            registration.pushManager.getSubscription().then(function (subscription) {
                if (subscription) {
                    subscription.unsubscribe().then(function (successful) {
                        showSuccess('Notifikasi dimatikan.');
                        setSwitch(false);
                    }).catch(function (e) {
                        console.error('Unsubscribe failed:', e);
                        alert("Gagal menonaktifkan notifikasi.");
                        setSwitch(true); // Revert
                    });
                } else {
                    setSwitch(false); // Already unsubscribed
                }
            });
        });
    }

    // Utility for VAPID Key conversion
    function urlBase64ToUint8Array(base64String) {
        const padding = '='.repeat((4 - base64String.length % 4) % 4);
        const base64 = (base64String + padding).replace(/\-/g, '+').replace(/_/g, '/');
        const rawData = window.atob(base64);
        const outputArray = new Uint8Array(rawData.length);
        for (let i = 0; i < rawData.length; ++i) {
            outputArray[i] = rawData.charCodeAt(i);
        }
        return outputArray;
    }

});