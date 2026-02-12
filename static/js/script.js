/* 1. Navigation Logic
function setActive(element) {
    document.querySelectorAll('.nav-item:not(.fab-btn)').forEach(item => {
        item.classList.remove('active');
    });
    element.classList.add('active');
}*/

// 2. Dark/Light Mode Logic (Checkbox Switch)
// 2. Dark/Light Mode Logic (Checkbox Switch)
const themeSwitch = document.getElementById('theme-switch');
const html = document.documentElement;

// Load saved theme
const savedTheme = localStorage.getItem('theme') || 'light';
html.setAttribute('data-theme', savedTheme);
if (themeSwitch) {
    themeSwitch.checked = (savedTheme === 'dark');
    themeSwitch.addEventListener('change', triggerThemeChange);
}

function toggleThemeFromRow(e) {
    if (themeSwitch && e.target !== themeSwitch && !e.target.classList.contains('slider')) {
        themeSwitch.checked = !themeSwitch.checked;
        triggerThemeChange();
    }
    e.stopPropagation();
}

function triggerThemeChange() {
    if (!themeSwitch) return;
    const newTheme = themeSwitch.checked ? 'dark' : 'light';
    html.setAttribute('data-theme', newTheme);
    localStorage.setItem('theme', newTheme);

    // Check if updateChart exists before calling
    if (typeof updateChart === 'function') {
        updateChart(newTheme);
    }
}


// Script untuk menampilkan sapaan berdasarkan waktu
function getGreeting() {
    const hour = new Date().getHours();
    let greeting = "";

    if (hour >= 4 && hour < 11) {
        greeting = "Selamat Pagi,";
    } else if (hour >= 11 && hour < 15) {
        greeting = "Selamat Siang,";
    } else if (hour >= 15 && hour < 18) {
        greeting = "Selamat Sore,";
    } else {
        greeting = "Selamat Malam,";
    }

    return greeting;
}

const greetingEl = document.getElementById("greeting");
if (greetingEl) {
    greetingEl.textContent = getGreeting();
}


/* --- FAB MENU LOGIC (UPDATED FOR GRID) --- */
function toggleFabMenu() {
    const fabBtn = document.getElementById('mainFabBtn');
    const fabPanel = document.getElementById('fabPanel'); // Ganti selector ID
    const fabOverlay = document.getElementById('fabOverlay');

    // Toggle class untuk visual
    const isActive = fabPanel.classList.contains('show');

    if (isActive) {
        // CLOSE
        fabPanel.classList.remove('show');
        fabOverlay.classList.remove('show');
        fabBtn.classList.remove('active-fab');
    } else {
        // OPEN
        fabPanel.classList.add('show');
        fabOverlay.classList.add('show');
        fabBtn.classList.add('active-fab');
    }
}

// Close on Scroll (Optional UX improvement)
window.addEventListener('scroll', () => {
    const fabPanel = document.getElementById('fabPanel');
    if (fabPanel && fabPanel.classList.contains('show')) {
        toggleFabMenu();
    }
    // Tutup juga mobile FAB saat scroll
    closeMobileFab();
});


/* --- MOBILE SPEED DIAL FAB LOGIC --- */
function toggleMobileFab() {
    const container = document.querySelector('.mobile-fab-container');
    if (!container) return;

    const count = parseInt(container.dataset.fabCount);

    // Jika hanya 1 aksi → langsung navigasi/eksekusi
    if (count === 1) {
        const onclickAttr = container.dataset.fabOnclick;
        if (onclickAttr) {
            new Function(onclickAttr)();
        } else {
            window.location.href = container.dataset.fabHref;
        }
        return;
    }

    // Jika > 1 aksi → toggle speed dial
    container.classList.toggle('open');
}

function closeMobileFab() {
    const container = document.querySelector('.mobile-fab-container');
    if (container && container.classList.contains('open')) {
        container.classList.remove('open');
    }
}

/* --- GLOBAL LOADER LOGIC --- */
let loaderTimeout;

function hideLoader() {
    const loader = document.getElementById('loading-overlay');
    if (loaderTimeout) clearTimeout(loaderTimeout);
    if (loader) {
        loader.classList.remove('show');
    }
}

window.addEventListener('pageshow', hideLoader); // Fix for Back/Forward Cache (bfcache)
window.addEventListener('load', hideLoader);     // Ensure hidden on load

document.addEventListener('click', function (e) {
    const link = e.target.closest('a');
    if (link) {
        const href = link.getAttribute('href');
        const target = link.getAttribute('target');

        if (href &&
            !href.startsWith('#') &&
            !href.startsWith('javascript:') &&
            target !== '_blank' &&
            !e.ctrlKey && !e.metaKey &&
            !link.dataset.ignoreLoader) {

            // Only show loader if navigation takes longer than 300ms
            loaderTimeout = setTimeout(() => {
                const loader = document.getElementById('loading-overlay');
                if (loader) {
                    loader.classList.add('show');
                }
            }, 300);
        }
    }
});