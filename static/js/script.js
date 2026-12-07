
// open the enlarged image
function openGallery(imageSrc) {
    const modal = document.getElementById("gallery-modal");
    const modalImage = document.getElementById("gallery-modal-image");
    modalImage.src = imageSrc;
    modal.style.display = "flex";
}
// close the enlarged image
function closeGallery() {
    const modal = document.getElementById("gallery-modal");
    modal.style.display = "none";
}

// scroll merchandise left or right
function scrollMerch(direction, carouselId = "merch-carousel") {

  // find the merchandise carousel
  const carousel = document.getElementById(carouselId);

  // find the first product card
  let card = null;
  if (carousel) {
      card = carousel.querySelector(".merch-card");
  }

  // stop if no products exist
  if (!carousel || !card) {
      return;
  }

  // get the width of one card and the space between cards
  const cardWidth = card.getBoundingClientRect().width;
  const gap = parseFloat(getComputedStyle(carousel).gap) || 0;

  // move one product at a time
  carousel.scrollBy({
      left: direction * (cardWidth + gap),
      behavior: "smooth"
  });
}
// restore the saved theme and update the button
const themeToggle = document.getElementById("theme-toggle");
const root = document.documentElement;

function setTheme(theme) {
    if (theme === "light") {
        root.setAttribute("data-theme", "light");
        themeToggle.textContent = "Dark Mode";
        themeToggle.setAttribute("aria-pressed", "true");
        themeToggle.setAttribute("aria-label", "Switch to dark mode");
    } else {
        root.removeAttribute("data-theme");
        themeToggle.textContent = "Light Mode";
        themeToggle.setAttribute("aria-pressed", "false");
        themeToggle.setAttribute("aria-label", "Switch to light mode");
    }
}

if (themeToggle) {
    setTheme(localStorage.getItem("side-b-theme"));
    themeToggle.addEventListener("click", function () {
        let theme = "light";
        if (root.getAttribute("data-theme") === "light") {
            theme = "dark";
        }
        setTheme(theme);
        localStorage.setItem("side-b-theme", theme);
    });
}
