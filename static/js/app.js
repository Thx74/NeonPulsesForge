document.addEventListener('DOMContentLoaded', () => {
    const body = document.body;
    const roleSwitcher = document.getElementById('roleSwitcher');
    const sidebar = document.getElementById('sidebar');
    const sidebarToggle = document.getElementById('sidebarToggle');
    const storageKey = 'pulseforge-demo-role';
    const defaultRole = body.dataset.defaultRole || 'client';

    const applyRole = (role) => {
        document.querySelectorAll('[data-role-menu]').forEach((menu) => {
            menu.hidden = menu.dataset.roleMenu !== role;
        });
        if (roleSwitcher) {
            roleSwitcher.value = role;
        }
        localStorage.setItem(storageKey, role);
    };

    const savedRole = localStorage.getItem(storageKey) || defaultRole;
    applyRole(savedRole);

    if (roleSwitcher) {
        roleSwitcher.addEventListener('change', (event) => applyRole(event.target.value));
    }

    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', () => sidebar.classList.toggle('is-open'));
        document.addEventListener('click', (event) => {
            if (window.innerWidth > 900) return;
            if (!sidebar.contains(event.target) && event.target !== sidebarToggle) {
                sidebar.classList.remove('is-open');
            }
        });
    }

    const path = window.location.pathname.replace(/\/$/, '') || '/';
    document.querySelectorAll('[data-nav-link]').forEach((link) => {
        const href = link.getAttribute('href').replace(/\/$/, '') || '/';
        if (href === path) {
            link.classList.add('is-active');
        }
    });

    const toastStack = document.getElementById('toastStack');
    const showToast = (message) => {
        if (!toastStack) return;
        const toast = document.createElement('div');
        toast.className = 'toast';
        toast.textContent = message;
        toastStack.appendChild(toast);
        requestAnimationFrame(() => toast.classList.add('is-visible'));
        window.setTimeout(() => {
            toast.classList.remove('is-visible');
            window.setTimeout(() => toast.remove(), 220);
        }, 2600);
    };

    document.querySelectorAll('[data-toast]').forEach((button) => {
        button.addEventListener('click', () => showToast(button.dataset.toast));
    });
});
