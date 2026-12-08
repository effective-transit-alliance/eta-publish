(() => {
    // A time a page says is in UTC in its markup,
    // since the page was built before anyone read it, wherever they are;
    // shown instead in the reader's own time zone,
    // the time as 12 or 24 hours as the reader's locale has it.
    // The date is written as `data-local` says the page writes it beside it:
    // `iso`, as in `2026-12-07`, or `long`, as in `December 7, 2026`.
    const two = (n) => String(n).padStart(2, "0");
    for (const shown of document.querySelectorAll("time[data-local]")) {
        const at = new Date(shown.dateTime);
        const date =
            shown.dataset.local === "long"
                ? `${at.toLocaleDateString("en-US", { month: "long" })} ${at.getDate()}, ${at.getFullYear()}`
                : `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`;
        const time = at.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
        shown.textContent = `${date} ${time}`;
    }
})();
