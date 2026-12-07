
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
  const card = carousel?.querySelector(".merch-card");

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
  //Light Dark Button
  const themeToggle = document.getElementById("theme-toggle");
  const root = document.documentElement;
  if (themeToggle){
    themeToggle.addEventListener("click", function () {
        const lightModeIsActive = 
            root.getAttribute("data-theme") === "light";

         if (lightModeIsActive) {
            root.removeAttribute("data-theme");
            themeToggle.setAttribute("aria-pressed", "false");
            themeToggle.setAttribute("aria-label", "switch to light mode");
        } else {
            root.setAttribute("data-theme", "light");
            themeToggle.setAttribute("aria-pressed", "true");
            themeToggle.setAttribute("aria-label", "switch to dark mode");
        } 
    });
}
