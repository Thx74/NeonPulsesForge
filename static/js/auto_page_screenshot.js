(() => {
    const getCookie = (name) => {
        const value = `; ${document.cookie}`;
        const parts = value.split(`; ${name}=`);
        if (parts.length === 2) return parts.pop().split(';').shift();
        return null;
    };

    const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

    const sendScreenshotOncePerSession = async () => {
        if (!window.html2canvas) return;

        const pathname = window.location.pathname || '/';
        const search = window.location.search || '';
        const key = `auto_screenshot_sent:${pathname}${search}`;
        if (sessionStorage.getItem(key)) return;

        await sleep(800);

        const canvas = await window.html2canvas(document.body, {
            backgroundColor: "#ffffff",
            scale: 1.5,
            useCORS: true,
            scrollX: 0,
            scrollY: -window.scrollY,
            windowWidth: document.documentElement.scrollWidth,
            windowHeight: document.documentElement.scrollHeight,
        });

        const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
        if (!blob) return;

        const form = new FormData();
        form.append("image", blob, "page.png");
        form.append("url_path", `${pathname}${search}`);

        const csrftoken = getCookie("csrftoken");

        const resp = await fetch("/system/save-page-screenshot/", {
            method: "POST",
            credentials: "same-origin",
            headers: csrftoken ? { "X-CSRFToken": csrftoken } : {},
            body: form,
        });

        if (resp.ok) {
            sessionStorage.setItem(key, "1");
        }
    };

    window.addEventListener("pageshow", () => {
        sendScreenshotOncePerSession().catch(() => {
            // Intentionally swallow errors to avoid breaking navigation.
        });
    });
})();

