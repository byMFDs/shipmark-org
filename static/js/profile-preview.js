// Live preview of the profile card on the settings page.
// Live preview on the settings page: the profile card follows the fields as you type.
// Nothing is saved here and nothing is sent: it only copies text. Without JS the card shows the saved values.
// A chosen picture is read in the browser (FileReader -> data: URL), so it never leaves the device until Save.

const card = document.querySelector("[data-profile-preview]");

if (card) {
  // Find a form field by name.
  const field = (name) => document.getElementById(`id_${name}`);
  // Find the data spot in the preview card.
  const slot = (name) => card.querySelector(`[data-pv="${name}"]`);
  const avatarSlot = card.querySelector("[data-pv-avatar]");
  const nameSlot = slot("display_name");

  // Build initials from the display name.
  function initials(text) {
    const parts = text.split(/[\s_.-]+/).filter(Boolean);
    return (parts.slice(0, 2).map((p) => p[0]).join("") || "?").toUpperCase();
  }

  // Update a label without inserting HTML.
  function setText(name, value) {
    const el = slot(name);
    if (!el) return;
    el.textContent = value;
    el.hidden = value === "";
  }

  // Sync a field with the card while typing.
  function bind(name, read) {
    const input = field(name);
    if (!input) return;
    // Pass the current value to the matching label.
    const update = () => setText(name, read(input).trim());
    input.addEventListener("input", update);
    input.addEventListener("change", update);
  }

  // Name: falls back to the username while the field is empty.
  const nameInput = field("display_name");
  const username = nameSlot?.dataset.fallback || "";
  // Show the name, or the login if the name is empty.
  const showName = () => {
    const value = nameInput.value.trim() || username;
    nameSlot.textContent = value;
    return value;
  };
  if (nameInput && nameSlot) {
    // Update the name and initials while typing.
    nameInput.addEventListener("input", () => {
      showName();
      if (avatarSlot?.querySelector(".avatar--initials")) showInitials();
    });
  }

  // Replace the picture with initials.
  function showInitials() {
    const span = document.createElement("span");
    span.className = "avatar avatar--96 avatar--initials";
    span.setAttribute("role", "img");
    span.setAttribute("aria-label", nameSlot.textContent);
    span.textContent = initials(nameSlot.textContent);
    avatarSlot.replaceChildren(span);
  }

  bind("headline", (input) => input.value);
  bind("location", (input) => input.value);
  bind("status", (select) => (select.value ? select.selectedOptions[0].text : ""));

  // Picture: a chosen file replaces the avatar; "remove" shows initials.
  const picture = document.querySelector("[data-preview-file=avatar]");
  const remove = field("remove_avatar");
  // Read the chosen picture right in the browser.
  picture?.addEventListener("change", () => {
    const file = picture.files[0];
    if (!file || !file.type.startsWith("image/")) return;
    const reader = new FileReader();
    // Put the new avatar into the preview card.
    reader.addEventListener("load", () => {
      const img = document.createElement("img");
      img.className = "avatar avatar--96";
      img.width = img.height = 96;
      img.alt = nameSlot.textContent;
      img.src = reader.result;
      avatarSlot.replaceChildren(img);
      if (remove) remove.checked = false;
    });
    reader.readAsDataURL(file);
  });
  // Show initials after avatar removal is chosen.
  remove?.addEventListener("change", () => {
    if (remove.checked) showInitials();
  });
}

// Preview the selected cover and crop on the device before saving.
function bindCoverPreview(preview) {
  const upload = document.querySelector("[data-preview-file=cover]");
  const remove = document.getElementById("id_remove_cover");
  const focusChoices = document.querySelectorAll('input[name="cover_focus"]');
  const image = preview.querySelector("img") || document.createElement("img");
  const savedImage = image.getAttribute("src");
  let pendingImage = "";
  image.alt = preview.dataset.imageAlt;

  // Prefer a new upload, then show the saved cover if it is still selected.
  function updateCover() {
    const source = pendingImage || (!remove?.checked && savedImage);
    preview.hidden = !source;
    if (!source) return;
    if (image.getAttribute("src") !== source) image.src = source;
    if (!image.isConnected) preview.append(image);
    const focus = document.querySelector('input[name="cover_focus"]:checked');
    image.dataset.focus = (pendingImage && focus?.value) || "center";
  }

  // Read an image selection and ignore it if the user has already chosen another file.
  upload.addEventListener("change", () => {
    const file = upload.files[0];
    pendingImage = "";
    updateCover();
    if (!file?.type.startsWith("image/")) return;
    const reader = new FileReader();
    // Use the file once it is ready and still selected.
    reader.addEventListener("load", () => {
      if (upload.files[0] !== file) return;
      pendingImage = reader.result;
      updateCover();
    });
    reader.readAsDataURL(file);
  });
  remove?.addEventListener("change", updateCover);
  // Redraw when the user picks a different part of the image.
  focusChoices.forEach((option) => option.addEventListener("change", updateCover));
}

const coverPreview = document.querySelector("[data-cover-preview]");
if (coverPreview) bindCoverPreview(coverPreview);

// Add a suggested tag to the normal skills field.
function addSkill(event) {
  const input = document.getElementById("id_skills_text");
  const skill = event.currentTarget.dataset.addSkill;
  const values = input.value.split(",").map((value) => value.trim()).filter(Boolean);
  if (values.length < 10 && !values.some((value) => value.toLowerCase() === skill)) {
    values.push(skill);
    input.value = values.join(", ");
    input.focus();
  }
}

document.querySelectorAll("[data-add-skill]").forEach((button) => button.addEventListener("click", addSkill));
