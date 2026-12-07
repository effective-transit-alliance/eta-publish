(() => {
    // When the commit a drafts site page was built from was made is in UTC,
    // since the page was built before anyone read it, wherever they are;
    // shown instead in the reader's own time zone,
    // the time as 12 or 24 hours as the reader's locale has it.
    const committed = document.querySelector(".built time");
    if (committed) {
        const at = new Date(committed.dateTime);
        const two = (n) => String(n).padStart(2, "0");
        const date = `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`;
        const time = at.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
        committed.textContent = `${date} ${time}`;
    }
    // The pull request a drafts site page was built from is only its number;
    // its title is a tooltip beside it, which `built.css` shows on hover and focus.
    // A touch screen has neither, so a long press on the number shows it
    // instead of the browser's menu for the link, and a tap anywhere else hides it,
    // while a tap on the number still follows the link.
    // Android says a press is long with `contextmenu`; iOS says nothing,
    // so a timer says it there, as `publication.js` does for its references.
    // About how long a phone waits before calling a touch a long press.
    const PRESS = 500;
    const pull = document.querySelector(".built-pull");
    if (!pull) {
        return;
    }
    let pressing = 0;
    let pressed = false;
    const hold = () => {
        clearTimeout(pressing);
        pull.classList.add("built-open");
        pressed = true;
    };
    pull.addEventListener(
        "touchstart",
        () => {
            pressed = false;
            clearTimeout(pressing);
            pressing = setTimeout(hold, PRESS);
        },
        { passive: true },
    );
    for (const name of ["touchmove", "touchcancel"]) {
        pull.addEventListener(name, () => clearTimeout(pressing), { passive: true });
    }
    // The press that showed the title is not also a tap on the link:
    // a touch's end cancelled is a touch with no click.
    pull.addEventListener("touchend", (event) => {
        clearTimeout(pressing);
        if (pressed) {
            pressed = false;
            event.preventDefault();
        }
    });
    pull.addEventListener("contextmenu", (event) => {
        event.preventDefault();
        hold();
    });
    document.addEventListener(
        "touchstart",
        (event) => {
            if (!pull.contains(event.target)) {
                pull.classList.remove("built-open");
            }
        },
        { passive: true },
    );
    // Hidden on Escape too, while the link keeps its focus or the pointer stays on it.
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            pull.classList.remove("built-open");
            pull.classList.add("built-dismissed");
        }
    });
    for (const name of ["focusout", "pointerleave"]) {
        pull.addEventListener(name, () => pull.classList.remove("built-dismissed"));
    }
})();
