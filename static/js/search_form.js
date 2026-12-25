(function () {
  function showLoader(message) {
    const overlay = document.getElementById("fc-loading-overlay");
    const textEl = document.getElementById("fc-loading-text");
    if (textEl && message) {
      textEl.textContent = message;
    }
    if (overlay) {
      overlay.style.display = "flex";
    }
  }

  function hideLoader() {
    const overlay = document.getElementById("fc-loading-overlay");
    if (overlay) {
      overlay.style.display = "none";
    }
  }

  window.addEventListener("pageshow", hideLoader);
  window.addEventListener("pagehide", hideLoader);

  function localTodayIso() {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return y + "-" + m + "-" + d;
  }

  document.addEventListener("DOMContentLoaded", function () {
    const returnWrap = document.getElementById("return-date-group");
    const depInput = document.getElementById("id_departure_date");
    const returnInput = document.getElementById("id_return_date");
    const tripRadios = document.querySelectorAll('input[name="trip_type"]');
    const swapBtn = document.getElementById("swap-airports-btn");
    const originInput = document.getElementById("id_origin");
    const destInput = document.getElementById("id_destination");

    const todayIso = localTodayIso();

    function syncDateBounds() {
      if (depInput) {
        depInput.setAttribute("min", todayIso);
        if (depInput.value && depInput.value < todayIso) {
          depInput.value = todayIso;
        }
      }
      if (returnInput) {
        const minReturn = depInput && depInput.value && depInput.value >= todayIso ? depInput.value : todayIso;
        returnInput.setAttribute("min", minReturn);
        if (returnInput.value && returnInput.value < minReturn) {
          returnInput.value = minReturn;
        }
      }
    }

    function updateReturnVisibility() {
      const selected = document.querySelector('input[name="trip_type"]:checked');
      if (!selected || !returnWrap || !returnInput) return;
      const isRoundTrip = selected.value === "round_trip";
      returnWrap.style.opacity = isRoundTrip ? "1" : "0.5";
      returnInput.disabled = !isRoundTrip;
      if (!isRoundTrip) {
        returnInput.value = "";
      } else {
        syncDateBounds();
      }
    }

    if (depInput) {
      depInput.addEventListener("change", syncDateBounds);
      depInput.addEventListener("input", syncDateBounds);
    }
    if (returnInput) {
      returnInput.addEventListener("change", syncDateBounds);
    }

    syncDateBounds();
    tripRadios.forEach(function (radio) {
      radio.addEventListener("change", updateReturnVisibility);
    });
    updateReturnVisibility();

    if (swapBtn && originInput && destInput) {
      swapBtn.addEventListener("click", function () {
        const tmp = originInput.value;
        originInput.value = destInput.value;
        destInput.value = tmp;
      });
    }

    document.querySelectorAll("form[data-loading-message]").forEach(function (form) {
      form.addEventListener("submit", function () {
        showLoader(form.getAttribute("data-loading-message"));
      });
    });

    document.querySelectorAll("a[data-loading-message]").forEach(function (link) {
      link.addEventListener("click", function () {
        showLoader(link.getAttribute("data-loading-message"));
      });
    });
  });
})();
