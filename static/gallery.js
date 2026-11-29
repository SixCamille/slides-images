const search = document.querySelector("#search");
const importer = document.querySelector("#import");
const results = document.querySelector("#results");
const more = document.querySelector("#more");
const searchStatus = document.querySelector("#search-status");
const importStatus = document.querySelector("#import-status");
let offset = 0;
let parameters;
let controller;

function card(item) {
  const article = document.createElement("article");
  const preview = document.createElement("a");
  preview.href = item.url;
  const image = document.createElement("img");
  image.src = item.thumbnail_url;
  image.loading = "lazy";
  image.alt = item.title;
  preview.append(image);
  const title = document.createElement("h2");
  title.textContent = item.title;
  const details = document.createElement("p");
  details.textContent = [item.description, item.style, ...item.tags].filter(Boolean).join(" · ");
  const download = document.createElement("a");
  download.href = item.url + "?download";
  download.textContent = "Télécharger";
  article.append(preview, title, details, download);
  return article;
}

async function load(reset) {
  controller?.abort();
  const active = new AbortController();
  controller = active;
  if (reset) {
    offset = 0;
    parameters = new URLSearchParams(new FormData(search));
    results.replaceChildren();
  }
  more.disabled = true;
  searchStatus.textContent = "Recherche…";
  try {
    parameters.set("offset", offset);
    const response = await fetch("/api/images?" + parameters, {signal: active.signal});
    if (!response.ok) throw new Error();
    const {images} = await response.json();
    results.append(...images.map(card));
    offset += images.length;
    more.hidden = images.length < 30;
    searchStatus.textContent = offset ? "" : "Aucun visuel trouvé.";
  } catch (error) {
    if (!active.signal.aborted) searchStatus.textContent = "La recherche a échoué.";
  } finally {
    if (active === controller) more.disabled = false;
  }
}

search.addEventListener("submit", (event) => {
  event.preventDefault();
  load(true);
});
more.addEventListener("click", () => load(false));

importer.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fields = new FormData(importer);
  const files = fields.getAll("files");
  fields.delete("files");
  const button = importer.querySelector("button");
  button.disabled = true;
  let added = 0;
  let existing = 0;
  const errors = [];
  for (const file of files) {
    importStatus.textContent = "Import de " + file.name + "…";
    const body = new FormData();
    for (const [key, value] of fields) body.set(key, value);
    if (files.length > 1 || !body.get("title").trim()) {
      body.set("title", file.name.replace(/\.[^.]+$/, ""));
    }
    body.set("image", file);
    try {
      const response = await fetch("/api/images", {
        method: "POST", headers: {"X-Gallery-Import": "1"}, body,
      });
      if (response.status === 413) throw new Error("fichier trop volumineux");
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.error || "import refusé");
      }
      if ((await response.json()).created) added++;
      else existing++;
    } catch (error) {
      errors.push(file.name + " (" + error.message + ")");
    }
  }
  importStatus.textContent = [
    added + " ajouté(s)", existing + " déjà présent(s)", ...errors,
  ].join(" · ");
  if (!errors.length) importer.elements.files.value = "";
  button.disabled = false;
  if (added) await load(true);
});

load(true);
