async function clinicalRequest(path, options = {}) {
    const url = new URL(path, window.location.origin);
    if (url.origin !== window.location.origin) throw new Error("Clinical requests require the same origin.");
    const headers = new Headers(options.headers);
    if (!["GET", "HEAD"].includes((options.method || "GET").toUpperCase())) {
        const token = document.querySelector('meta[name="csrf-token"]')?.content;
        if (!token) throw new Error("Sign in again to save changes.");
        headers.set("X-CSRF-Token", token);
    }
    return fetch(url, {...options, headers, credentials: "same-origin", redirect: "error"});
}
