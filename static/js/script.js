
// ======================================
// EXAM SCAN - GLOBAL THEME MANAGEMENT
// ======================================

document.addEventListener("DOMContentLoaded", function () {

    const themeToggle = document.getElementById("themeToggle");

    // Get saved theme
    const savedTheme = localStorage.getItem("examScanTheme");

    // Apply saved theme
    if (savedTheme === "dark") {
        document.body.classList.add("dark");
    } else {
        document.body.classList.remove("dark");
    }

    // Update theme button
    function updateThemeButton() {

        if (!themeToggle) return;

        const isDark = document.body.classList.contains("dark");

        themeToggle.innerHTML = isDark
            ? "☀ <span>Light Mode</span>"
            : "☾ <span>Dark Mode</span>";
    }

    // Initial button update
    updateThemeButton();

    // Toggle theme
    if (themeToggle) {

        themeToggle.addEventListener("click", function () {

            document.body.classList.toggle("dark");

            const currentTheme =
                document.body.classList.contains("dark")
                    ? "dark"
                    : "light";

            // Save theme across pages
            localStorage.setItem("examScanTheme", currentTheme);

            updateThemeButton();

        });

    }

});
