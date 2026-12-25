(function () {
  function attachAutocomplete(input) {
    const wrapper = input.closest(".autocomplete-wrapper");
    if (!wrapper) return;

    const dropdown = document.createElement("div");
    dropdown.className = "autocomplete-dropdown";
    wrapper.appendChild(dropdown);

    let debounceTimer = null;

    function hideDropdown() {
      dropdown.style.display = "none";
      dropdown.innerHTML = "";
    }

    function renderItems(airports) {
      dropdown.innerHTML = "";
      if (!airports || airports.length === 0) {
        hideDropdown();
        return;
      }

      airports.forEach(function (airport) {
        const item = document.createElement("div");
        item.className = "autocomplete-item";
        item.innerHTML =
          '<div class="d-flex justify-content-between align-items-center">' +
          '<div><strong>' + airport.city + '</strong> <span class="text-muted small">(' + airport.country + ')</span>' +
          '<div class="small text-muted">' + airport.name + '</div></div>' +
          '<span class="badge bg-primary-subtle text-primary-emphasis fw-bold">' + airport.iata_code + '</span>' +
          "</div>";
        item.addEventListener("mousedown", function (e) {
          e.preventDefault();
          input.value = airport.label;
          hideDropdown();
        });
        dropdown.appendChild(item);
      });
      dropdown.style.display = "block";
    }

    input.addEventListener("input", function () {
      const q = input.value.trim();
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(function () {
        fetch("/api/airports/?q=" + encodeURIComponent(q))
          .then(function (r) {
            return r.json();
          })
          .then(function (data) {
            renderItems(data.airports || []);
          })
          .catch(function () {
            hideDropdown();
          });
      }, 180);
    });

    input.addEventListener("focus", function () {
      if (input.value.trim().length >= 1) {
        input.dispatchEvent(new Event("input"));
      }
    });

    document.addEventListener("click", function (e) {
      if (!wrapper.contains(e.target)) {
        hideDropdown();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".airport-autocomplete").forEach(attachAutocomplete);
  });
})();
