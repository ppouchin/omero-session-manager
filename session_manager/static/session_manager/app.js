"use strict";

const MASK = "\u2022".repeat(16);
const REVEAL_MS = 10000;

const bodyEl = document.getElementById("sessions-body");
const removeBtn = document.getElementById("remove-selected");
const selectAll = document.getElementById("select-all");

function csrfToken () {
    const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
}

function setStatus (message, isError) {
    const el = document.getElementById("status");
    el.textContent = message || "";
    el.className = "status " + (isError ? "error" : "ok");
}

// An expired session makes OMERO redirect API calls to the login page (HTML, status 200).
// The redirect target is the login URL, so reuse it and ask it to return to this page.
function parseJson (rsp) {
    const type = rsp.headers.get("Content-Type") || "";
    if (type.includes("application/json")) {
        return rsp.json();
    }
    if (rsp.redirected || rsp.status === 401 || rsp.status === 403) {
        const login = rsp.redirected ? new URL(rsp.url) : new URL("/webclient/login/", window.location.origin);
        login.search = "?url=" + encodeURIComponent(window.location.pathname + window.location.search);
        window.location.assign(login.href);
        return new Promise(() => {}); // page is navigating away
    }
    throw new Error(`Unexpected response (HTTP ${rsp.status})`);
}

function post (url, payload) {
    return fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: {
            "X-CSRFToken": csrfToken(),
            "Content-Type": "application/json"
        },
        body: JSON.stringify(payload || {})
    }).then(parseJson);
}

function el (tag, props, children) {
    const node = Object.assign(document.createElement(tag), props || {});
    (children || []).forEach((c) => node.append(c));
    return node;
}

// A value line; buttons always go on their own line below it.
function fieldLine (children) {
    return el("div", { className: "field" }, children);
}

function actionLine (children) {
    return el("div", { className: "actions" }, children);
}

// UUIDs are fetched only on demand and never kept in the DOM beyond the reveal timeout.
function fetchUuid (id) {
    return post(`api/sessions/${id}/uuid/`).then((data) => {
        if (!data.ok) {
            throw new Error(data.error || "Could not get UUID");
        }
        return data.uuid;
    });
}

function uuidCell (row) {
    const text = el("span", { className: "uuid", textContent: MASK });
    const showBtn = el("button", { type: "button", textContent: "Show" });
    const copyBtn = el("button", { type: "button", textContent: "Copy" });
    let timer = null;

    function hide () {
        clearTimeout(timer);
        text.textContent = MASK;
        showBtn.textContent = "Show";
    }

    showBtn.addEventListener("click", () => {
        if (showBtn.textContent === "Hide") {
            hide();
            return;
        }
        fetchUuid(row.id).then((uuid) => {
            text.textContent = uuid;
            showBtn.textContent = "Hide";
            timer = setTimeout(hide, REVEAL_MS);
        }).catch((err) => setStatus(err.message, true));
    });

    copyBtn.addEventListener("click", () => {
        fetchUuid(row.id)
            .then((uuid) => navigator.clipboard.writeText(uuid))
            .then(() => setStatus("UUID copied to clipboard", false))
            .catch((err) => setStatus(err.message, true));
    });

    return el("td", {}, [fieldLine([text]), actionLine([showBtn, copyBtn])]);
}

function descriptionCell (row) {
    const td = el("td");
    const label = el("span", { textContent: row.description || "" });
    const editBtn = el("button", { type: "button", textContent: row.description ? "Edit" : "Add description" });

    editBtn.addEventListener("click", () => {
        const input = el("input", {
            className: "description-input",
            type: "text",
            value: row.description || "",
            maxLength: 100,
            placeholder: "Session description"
        });
        const save = el("button", { type: "button", textContent: "Save" });
        const cancel = el("button", { type: "button", textContent: "Cancel" });

        save.addEventListener("click", () => {
            post(`api/sessions/${row.id}/description/`, { description: input.value }).then((data) => {
                if (!data.ok) {
                    throw new Error(data.error || "Could not save description");
                }
                setStatus("Session description saved", false);
                return loadSessions();
            }).catch((err) => setStatus(err.message, true));
        });
        cancel.addEventListener("click", loadSessions);
        input.addEventListener("keydown", (e) => {
            if (e.key === "Enter") { save.click(); }
            if (e.key === "Escape") { cancel.click(); }
        });

        td.replaceChildren(fieldLine([input]), actionLine([save, cancel]));
        input.focus();
    });

    td.append(fieldLine([label]), actionLine([editBtn]));
    return td;
}

function formatDuration (millis) {
    if (millis == null || millis <= 0) {
        return "none";
    }
    const minutes = Math.round(millis / 60000);
    if (minutes < 60) {
        return `${minutes} min`;
    }
    if (minutes < 1440) {
        return `${(minutes / 60).toFixed(minutes % 60 ? 1 : 0)} h`;
    }
    return `${(minutes / 1440).toFixed(minutes % 1440 ? 1 : 0)} d`;
}

// A time to live (> 0) that ends before "now" makes the server close the session right away.
function expiresImmediately (row, field, minutes) {
    const ttl = parseFloat(minutes) * 60000;
    return field === "timeToLive" && ttl > 0 && row.started != null && row.started + ttl <= Date.now();
}

function confirmImmediateExpiry (row) {
    const dialog = document.getElementById("ttl-warning-dialog");
    const elapsed = formatDuration(Date.now() - row.started);
    document.getElementById("ttl-warning-text").textContent =
        `This session started ${elapsed} ago. The new time to live is shorter than that, ` +
        "so the session will be closed immediately" +
        (row.current ? " and you will be logged out of the current Session Manager." : ".");
    return new Promise((resolve) => {
        const confirmBtn = document.getElementById("ttl-warning-confirm");
        const cancelBtn = document.getElementById("ttl-warning-cancel");
        const finish = (result) => {
            confirmBtn.onclick = cancelBtn.onclick = dialog.oncancel = null;
            dialog.close();
            resolve(result);
        };
        confirmBtn.onclick = () => finish(true);
        cancelBtn.onclick = () => finish(false);
        dialog.oncancel = (e) => {
            e.preventDefault();
            finish(false);
        };
        dialog.showModal();
    });
}

function timeoutCell (row, field, payloadField) {
    const td = el("td");
    const editBtn = el("button", { type: "button", textContent: "Edit" });

    editBtn.addEventListener("click", () => {
        const input = el("input", {
            className: "timeout-input",
            type: "number",
            min: 1,
            step: "any",
            value: row[field] > 0 ? Math.max(1, Math.round(row[field] / 60000)) : "",
            title: "minutes"
        });
        const save = el("button", { type: "button", textContent: "Save" });
        const cancel = el("button", { type: "button", textContent: "Cancel" });

        save.addEventListener("click", () => {
            const proceed = expiresImmediately(row, field, input.value)
                ? confirmImmediateExpiry(row)
                : Promise.resolve(true);
            proceed.then((ok) => {
                if (!ok) {
                    return loadSessions().then(() => null);
                }
                return post(`api/sessions/${row.id}/timeouts/`, { [payloadField]: input.value });
            }).then((data) => {
                if (data === null) {
                    return null;
                }
                if (!data.ok) {
                    throw new Error(data.error || "Could not update timeout");
                }
                setStatus("Timeout updated", false);
                return loadSessions();
            }).catch((err) => setStatus(err.message, true));
        });
        cancel.addEventListener("click", loadSessions);
        input.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                e.preventDefault();
                save.click();
            }
            if (e.key === "Escape") {
                e.preventDefault();
                cancel.click();
            }
        });

        td.replaceChildren(fieldLine([input, " min"]), actionLine([save, cancel]));
        input.focus();
    });

    td.append(fieldLine([formatDuration(row[field])]), actionLine([editBtn]));
    return td;
}

function endsOn (row) {
    if (!row.started || !(row.timeToLive > 0)) {
        return "n/a";
    }
    return new Date(row.started + row.timeToLive).toLocaleString();
}

function renderRows (rows) {
    selectAll.checked = false;
    updateRemoveButton();
    if (!rows.length) {
        bodyEl.replaceChildren(el("tr", {}, [el("td", { colSpan: 9, textContent: "No open sessions." })]));
        return;
    }
    bodyEl.replaceChildren(...rows.map((row) => {
        const checkbox = el("input", { type: "checkbox", disabled: row.current });
        checkbox.dataset.id = row.id;
        checkbox.title = row.current ? "The current session cannot be removed" : "";
        const selectCell = el("td", {}, [checkbox]);
        if (row.current) {
            selectCell.prepend(el("span", { className: "badge", textContent: "current" }));
        }
        return el("tr", {}, [
            selectCell,
            descriptionCell(row),
            uuidCell(row),
            el("td", {
                textContent: row.group || "unknown",
                title: row.group ? "" : "The group could not be determined for this session"
            }),
            el("td", { textContent: row.userAgent || "n/a" }),
            el("td", { textContent: row.started ? new Date(row.started).toLocaleString() : "n/a" }),
            el("td", { textContent: endsOn(row) }),
            timeoutCell(row, "timeToLive", "timeToLiveMinutes"),
            timeoutCell(row, "timeToIdle", "timeToIdleMinutes")
        ]);
    }));
}

function selectedIds () {
    return Array.from(bodyEl.querySelectorAll("input[type=checkbox]:checked"))
        .map((cb) => parseInt(cb.dataset.id, 10));
}

function updateRemoveButton () {
    removeBtn.disabled = selectedIds().length === 0;
}

function loadSessions () {
    return fetch("api/sessions/", { credentials: "same-origin" })
        .then(parseJson)
        .then((data) => {
            if (!data.ok) {
                throw new Error(data.error || "Could not load sessions");
            }
            renderRows(data.sessions);
        })
        .catch((err) => setStatus(`Load error: ${err.message}`, true));
}

function removeSelected () {
    const ids = selectedIds();
    if (!ids.length || !confirm(`Remove ${ids.length} selected session(s)?`)) {
        return;
    }
    post("api/sessions/delete/", { ids }).then((data) => {
        if (data.errors && data.errors.length) {
            setStatus(data.errors.map((e) => e.error).join("; "), true);
        } else if (data.ok) {
            setStatus(`Removed ${data.closed.length} session(s)`, false);
        } else {
            setStatus(data.error || "Removal failed", true);
        }
        return loadSessions();
    }).catch((err) => setStatus(err.message, true));
}

const createDialog = document.getElementById("create-dialog");
const createForm = document.getElementById("create-form");
const createError = document.getElementById("create-error");
const createGroup = document.getElementById("create-group");

function loadGroups () {
    return fetch("api/groups/", { credentials: "same-origin" })
        .then((rsp) => rsp.json())
        .then((data) => {
            if (!data.ok) {
                throw new Error(data.error || "Could not load groups");
            }
            createGroup.innerHTML = "";
            data.groups.forEach((name) => {
                const opt = document.createElement("option");
                opt.value = name;
                opt.textContent = name;
                if (name === data.current) {
                    opt.selected = true;
                }
                createGroup.appendChild(opt);
            });
        });
}

function openCreateDialog () {
    createForm.reset();
    createError.textContent = "";
    createDialog.showModal();
    document.getElementById("create-description").focus();
    loadGroups().catch((err) => {
        createError.textContent = err.message;
    });
}

function closeCreateDialog () {
    createForm.reset();
    createDialog.close();
}

function createSession (event) {
    event.preventDefault();
    const submit = document.getElementById("create-submit");
    const payload = {
        group: createGroup.value,
        description: document.getElementById("create-description").value,
        timeToLiveMinutes: document.getElementById("create-ttl").value,
        timeToIdleMinutes: document.getElementById("create-idle").value
    };
    submit.disabled = true;
    post("api/sessions/create/", payload).then((data) => {
        if (!data.ok) {
            throw new Error(data.error || "Could not create session");
        }
        closeCreateDialog();
        setStatus("Session created", false);
        return loadSessions();
    }).catch((err) => {
        createError.textContent = err.message;
    }).finally(() => {
        submit.disabled = false;
    });
}

document.getElementById("create").addEventListener("click", openCreateDialog);
document.getElementById("create-cancel").addEventListener("click", closeCreateDialog);
createForm.addEventListener("submit", createSession);
document.getElementById("welcome").textContent = `Signed in as ${window.PARAMS.firstName} ${window.PARAMS.lastName}`;
document.getElementById("refresh").addEventListener("click", loadSessions);
removeBtn.classList.add("danger");
removeBtn.addEventListener("click", removeSelected);
bodyEl.addEventListener("change", updateRemoveButton);
selectAll.addEventListener("change", () => {
    bodyEl.querySelectorAll("input[type=checkbox]:not(:disabled)")
        .forEach((cb) => { cb.checked = selectAll.checked; });
    updateRemoveButton();
});
loadSessions();
