const config = window.APP_CONFIG || {};
const apiBaseUrl = (config.apiBaseUrl || "").replace(/\/$/, "");
const tokenStorageKey = "mixtape.accessToken";
let accessToken = localStorage.getItem(tokenStorageKey);

const elements = {
  authPanel: document.querySelector("#auth-panel"),
  appPanel: document.querySelector("#app-panel"),
  hero: document.querySelector(".hero"),
  navigation: document.querySelector("#main-navigation"),
  accountAvatar: document.querySelector("#account-avatar"),
  accountLabel: document.querySelector("#account-label"),
  avatarUpload: document.querySelector("#avatar-upload"),
  avatarUploadLabel: document.querySelector(".avatar-upload-button"),
  removeAvatar: document.querySelector("#remove-avatar"),
  accountMessage: document.querySelector("#account-message"),
  signout: document.querySelector("#signout-button"),
  authForm: document.querySelector("#auth-form"),
  authHeading: document.querySelector("#auth-heading"),
  authEmail: document.querySelector("#auth-email"),
  authPassword: document.querySelector("#auth-password"),
  authSubmit: document.querySelector("#auth-submit"),
  authMode: document.querySelector("#auth-mode"),
  authMessage: document.querySelector("#auth-message"),
  homeView: document.querySelector("#home-view"),
  detailView: document.querySelector("#detail-view"),
  analyticsView: document.querySelector("#analytics-view"),
  mostPlayedView: document.querySelector("#most-played-view"),
  searchForm: document.querySelector("#search-form"),
  searchInput: document.querySelector("#playlist-search"),
  clearSearch: document.querySelector("#clear-search"),
  playlistCount: document.querySelector("#playlist-count"),
  playlistGrid: document.querySelector("#playlist-grid"),
  homeMessage: document.querySelector("#home-message"),
  pagination: document.querySelector("#pagination"),
  showCreate: document.querySelector("#show-create"),
  createForm: document.querySelector("#create-form"),
  cancelCreate: document.querySelector("#cancel-create"),
  playlistName: document.querySelector("#playlist-name"),
  playlistPublic: document.querySelector("#playlist-public"),
  detailContent: document.querySelector("#detail-content"),
  analyticsGrid: document.querySelector("#analytics-grid"),
  analyticsMessage: document.querySelector("#analytics-message"),
  mostPlayedList: document.querySelector("#most-played-list"),
  mostPlayedMessage: document.querySelector("#most-played-message"),
  mostPlayedPagination: document.querySelector("#most-played-pagination")
};

let isSignup = false;
let currentPage = 1;
let currentUser = null;
let currentSearch = "";
let playlistRequest = 0;
let mostPlayedPage = 1;

function showNotice(element, message = "", kind = "") {
  element.textContent = message;
  element.className = `notice ${kind}`.trim();
}

async function api(path, options = {}) {
  const { authenticated = true, ...requestOptions } = options;
  const isFormData = requestOptions.body instanceof FormData;
  const response = await fetch(`${apiBaseUrl}/api${path}`, {
    ...requestOptions,
    headers: {
      ...(!isFormData ? { "Content-Type": "application/json" } : {}),
      ...(authenticated && accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...requestOptions.headers
    }
  });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail || Object.values(body).flat().join(" ") || "Request failed.";
    const error = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    error.status = response.status;
    throw error;
  }
  return body;
}

function playlistCard(playlist, noticeElement) {
  const card = document.createElement("article");
  card.className = "playlist-card";
  card.innerHTML = `
    <a href="#playlist/${playlist.id}" aria-label="Open ${escapeHtml(playlist.name)}">
      <div class="card-art${playlist.artwork_url ? " has-artwork" : ""}" aria-hidden="true">
        ${playlist.artwork_url ? `<img class="card-art-image" src="${escapeHtml(playlist.artwork_url)}" alt="">` : "♫"}
      </div>
      <h3>${escapeHtml(playlist.name)}</h3>
    </a>
    ${playlist.owner_avatar_url ? `<div class="card-owner"><img src="${escapeHtml(playlist.owner_avatar_url)}" alt=""><span>Made by a mixtape member</span></div>` : ""}
    <p class="card-meta">${playlist.track_count} tracks · ${playlist.follower_count} followers</p>
    <div class="card-actions">
      <span class="badge">${playlist.is_public ? "PUBLIC" : "PRIVATE"}</span>
      ${playlist.is_public && playlist.owner_id !== currentUser.id
        ? `<button class="text-button follow-button" type="button" aria-pressed="${playlist.is_following}">${playlist.is_following ? "Following" : "＋ Follow"}</button>`
        : `<a class="text-button" href="#playlist/${playlist.id}">Open mix →</a>`}
    </div>`;
  card.querySelector(".follow-button")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const shouldFollow = !playlist.is_following;
    button.disabled = true;
    try {
      await api(`/playlists/${playlist.id}/follow/`, {
        method: shouldFollow ? "POST" : "DELETE"
      });
      playlist.is_following = shouldFollow;
      playlist.follower_count = Math.max(
        0,
        playlist.follower_count + (shouldFollow ? 1 : -1)
      );
      button.textContent = shouldFollow ? "Following" : "＋ Follow";
      button.setAttribute("aria-pressed", String(shouldFollow));
      card.querySelector(".card-meta").textContent =
        `${playlist.track_count} tracks · ${playlist.follower_count} followers`;
      showNotice(
        noticeElement,
        shouldFollow ? "Added to your followed mixes." : "Removed from your followed mixes.",
        "success"
      );
    } catch (error) {
      showNotice(noticeElement, error.message, "error");
    } finally {
      button.disabled = false;
    }
  });
  return card;
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[character]);
}

function renderCards(container, playlists, emptyMessage, noticeElement) {
  container.replaceChildren();
  if (!playlists.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = emptyMessage;
    container.append(empty);
    return;
  }
  playlists.forEach((playlist) => container.append(playlistCard(playlist, noticeElement)));
}

async function loadPlaylists(page = 1, search = currentSearch) {
  currentPage = page;
  currentSearch = search;
  const request = ++playlistRequest;
  elements.playlistGrid.setAttribute("aria-busy", "true");
  elements.playlistGrid.innerHTML = '<div class="empty-state">Loading playlists…</div>';
  showNotice(elements.homeMessage);
  elements.playlistCount.textContent = "";
  elements.clearSearch.hidden = !search;
  try {
    const query = new URLSearchParams({ page: String(page) });
    if (search) query.set("search", search);
    const result = await api(`/playlists/?${query.toString()}`);
    if (request !== playlistRequest) return;
    renderCards(
      elements.playlistGrid,
      result.results,
      search ? "No mixes match that search. Try another song or playlist name." : "No playlists yet. Create the first one.",
      elements.homeMessage
    );
    elements.playlistCount.textContent = search
      ? `${result.count} ${result.count === 1 ? "mix" : "mixes"} found for “${search}”`
      : `${result.count} ${result.count === 1 ? "mix" : "mixes"} to explore`;
    elements.pagination.replaceChildren();
    if (result.previous) {
      const previous = document.createElement("button");
      previous.className = "button button-quiet";
      previous.textContent = "← Previous";
      previous.addEventListener("click", () => loadPlaylists(page - 1, currentSearch));
      elements.pagination.append(previous);
    }
    if (result.next) {
      const next = document.createElement("button");
      next.className = "button button-quiet";
      next.textContent = "Next →";
      next.addEventListener("click", () => loadPlaylists(page + 1, currentSearch));
      elements.pagination.append(next);
    }
  } catch (error) {
    if (request !== playlistRequest) return;
    elements.playlistGrid.replaceChildren();
    showNotice(elements.homeMessage, error.message, "error");
  } finally {
    if (request === playlistRequest) {
      elements.playlistGrid.setAttribute("aria-busy", "false");
    }
  }
}

function makeTrackRow(track, index, isOwner) {
  const row = document.createElement("li");
  row.className = "track-row";
  row.draggable = isOwner;
  row.dataset.id = track.id;
  const audioSource = track.audio_url && track.can_count_plays
    ? `<audio class="track-audio" controls preload="none" src="${escapeHtml(track.audio_url)}"></audio>`
    : "";
  const embed = track.playback_type === "audiomack" && track.embed_url
    ? `<span class="provider-player-wrap"><iframe class="provider-player" src="${escapeHtml(track.embed_url)}" title="Play ${escapeHtml(track.title)} on Audiomack" loading="lazy" allow="autoplay; encrypted-media"></iframe><span class="playback-note">Use Audiomack's controls; playback speed and Mixtape play counts aren't available here.</span></span>`
    : "";
  const linkLabel = track.playback_type === "audiomack"
    ? "Open on Audiomack ↗"
    : track.url && track.playback_type === "external" && /(^|\.)boomplay\.com$/i.test(new URL(track.url).hostname)
      ? "Open on Boomplay ↗"
      : "Source ↗";
  row.innerHTML = `
    <span class="track-number">${String(index + 1).padStart(2, "0")}</span>
    <span class="track-info">
      <span class="track-title">${escapeHtml(track.title)}</span>
      ${track.playlist_name ? `<a class="ranked-playlist" href="#playlist/${track.playlist_id}">${escapeHtml(track.playlist_name)}</a>` : ""}
      <span class="track-play-count">${track.play_count || 0} plays</span>
    </span>
    ${audioSource}
    ${embed}
    ${isOwner ? `<label class="track-audio-upload-button">${track.playback_type === "upload" ? "Replace audio" : "Attach audio"}<input type="file" accept="audio/*"></label>` : ""}
    ${track.url ? `<a class="track-link" href="${escapeHtml(track.url)}" target="_blank" rel="noopener noreferrer">${linkLabel}</a>` : ""}
    ${isOwner ? `<button class="text-button remove-track" type="button" aria-label="Remove ${escapeHtml(track.title)}">Remove</button>` : ""}`;
  const audio = row.querySelector(".track-audio");
  if (audio && track.can_count_plays) observeTrackPlay(audio, track, row);
  row.querySelector(".track-audio-upload-button input")?.addEventListener("change", async (event) => {
    const file = event.currentTarget.files[0];
    if (!file) return;
    const body = new FormData();
    body.append("audio_file", file);
    try {
      await api(`/tracks/${track.id}/`, { method: "PATCH", body });
      await loadDetail(location.hash.split("/")[1]);
    } catch (error) {
      showNotice(elements.detailContent.querySelector(".notice"), error.message, "error");
    }
  });
  row.querySelector(".remove-track")?.addEventListener("click", async () => {
    try {
      await api(`/tracks/${track.id}/`, { method: "DELETE" });
      await loadDetail(location.hash.split("/")[1]);
    } catch (error) {
      showNotice(elements.detailContent.querySelector(".notice"), error.message, "error");
    }
  });
  return row;
}

function observeTrackPlay(audio, track, row) {
  let listenedSeconds = 0;
  let previousTime = audio.currentTime;
  let previousWallTime = performance.now();
  let counted = false;
  const resetPlaybackPosition = () => {
    previousTime = audio.currentTime;
    previousWallTime = performance.now();
  };
  audio.addEventListener("play", resetPlaybackPosition);
  audio.addEventListener("seeked", resetPlaybackPosition);
  audio.addEventListener("ended", () => {
    listenedSeconds = 0;
    resetPlaybackPosition();
    counted = false;
  });
  audio.addEventListener("timeupdate", async () => {
    const currentTime = audio.currentTime;
    const now = performance.now();
    const advanced = currentTime - previousTime;
    const elapsed = Math.max(0, (now - previousWallTime) / 1000);
    previousTime = currentTime;
    previousWallTime = now;
    const expectedMaximum = Math.max(1.5, elapsed * audio.playbackRate * 1.5);
    if (advanced > 0 && advanced <= expectedMaximum) listenedSeconds += advanced;
    if (listenedSeconds < 30 || counted) return;
    counted = true;
    try {
      const result = await api(`/tracks/${track.id}/play/`, { method: "POST" });
      track.play_count = result.play_count;
      row.querySelector(".track-play-count").textContent = `${result.play_count} plays`;
    } catch (error) {
      showNotice(
        elements.detailContent.contains(row)
          ? elements.detailContent.querySelector(".notice")
          : elements.mostPlayedMessage,
        error.message,
        "error"
      );
    }
  });
}

function setupPlaylistPlayer(list, notice) {
  const getTracks = () => [...list.querySelectorAll(".track-audio")].map((audio) => ({
    audio,
    title: audio.closest(".track-row").querySelector(".track-title").textContent
  }));
  if (!getTracks().length) return;

  const player = document.createElement("div");
  player.className = "playlist-player";
  player.innerHTML = `
    <span class="player-current" aria-live="polite">Choose a track to begin.</span>
    <div class="player-actions">
      <button class="button button-quiet" type="button" data-player-previous aria-label="Previous track">Previous</button>
      <button class="button button-primary" type="button" data-player-toggle aria-label="Play track">Play</button>
      <button class="button button-quiet" type="button" data-player-next aria-label="Next track">Next</button>
      <button class="button button-quiet" type="button" data-player-stop aria-label="Stop playback">Stop</button>
      <label class="player-speed">Speed
        <select aria-label="Playback speed">
          <option value="0.75">0.75×</option>
          <option value="1" selected>1×</option>
          <option value="1.25">1.25×</option>
          <option value="1.5">1.5×</option>
          <option value="2">2×</option>
        </select>
      </label>
    </div>`;
  list.before(player);

  const currentLabel = player.querySelector(".player-current");
  const previousButton = player.querySelector("[data-player-previous]");
  const toggleButton = player.querySelector("[data-player-toggle]");
  const nextButton = player.querySelector("[data-player-next]");
  const stopButton = player.querySelector("[data-player-stop]");
  const speedSelect = player.querySelector(".player-speed select");
  let activeAudio = null;
  let stoppedAudio = null;

  const getActiveIndex = (tracks) =>
    tracks.findIndex(({ audio }) => audio === activeAudio);
  const setStatus = (state) => {
    const activeTrack = getTracks().find(({ audio }) => audio === activeAudio);
    currentLabel.textContent = activeTrack ? `${state}: ${activeTrack.title}` : state;
  };
  const updateControls = () => {
    const tracks = getTracks();
    const activeIndex = getActiveIndex(tracks);
    previousButton.disabled = activeIndex < 0
      || (activeIndex === 0 && activeAudio.currentTime <= 3);
    nextButton.disabled = !tracks.length || activeIndex === tracks.length - 1;
    stopButton.disabled = !activeAudio;
    toggleButton.textContent = activeAudio && !activeAudio.paused ? "Pause" : "Play";
    toggleButton.setAttribute(
      "aria-label",
      activeAudio && !activeAudio.paused ? "Pause playback" : "Play track"
    );
  };
  const handlePlayError = (error) => {
    setStatus("Unable to play");
    showNotice(notice, error.message, "error");
    updateControls();
  };
  const playActive = () => {
    if (!activeAudio) {
      playTrack(0);
      return;
    }
    if (activeAudio.ended) activeAudio.currentTime = 0;
    activeAudio.playbackRate = Number(speedSelect.value);
    try {
      const playPromise = activeAudio.play();
      if (playPromise) playPromise.catch(handlePlayError);
    } catch (error) {
      handlePlayError(error);
    }
  };
  const playTrack = (index) => {
    const tracks = getTracks();
    const selected = tracks[index];
    if (!selected) return;
    activeAudio = selected.audio;
    tracks.forEach(({ audio }) => {
      if (audio !== activeAudio) audio.pause();
    });
    if (activeAudio.readyState > 0) activeAudio.currentTime = 0;
    setStatus("Playing");
    updateControls();
    playActive();
  };

  getTracks().forEach(({ audio }) => {
    audio.addEventListener("play", () => {
      activeAudio = audio;
      stoppedAudio = null;
      getTracks().forEach(({ audio: otherAudio }) => {
        if (otherAudio !== audio) otherAudio.pause();
      });
      audio.playbackRate = Number(speedSelect.value);
      setStatus("Playing");
      updateControls();
    });
    audio.addEventListener("pause", () => {
      if (audio !== activeAudio || audio === stoppedAudio || audio.ended) return;
      setStatus("Paused");
      updateControls();
    });
    audio.addEventListener("ended", () => {
      if (audio !== activeAudio) return;
      const tracks = getTracks();
      const nextIndex = getActiveIndex(tracks) + 1;
      if (nextIndex < tracks.length) playTrack(nextIndex);
      else {
        setStatus("Finished");
        updateControls();
      }
    });
    audio.addEventListener("timeupdate", () => {
      if (audio === activeAudio) updateControls();
    });
  });

  previousButton.addEventListener("click", () => {
    const tracks = getTracks();
    const index = getActiveIndex(tracks);
    if (index < 0) return;
    if (activeAudio.currentTime > 3) playTrack(index);
    else playTrack(index - 1);
  });
  toggleButton.addEventListener("click", () => {
    if (activeAudio && !activeAudio.paused) activeAudio.pause();
    else playActive();
  });
  nextButton.addEventListener("click", () => {
    const tracks = getTracks();
    const index = getActiveIndex(tracks);
    playTrack(index < 0 ? 0 : index + 1);
  });
  stopButton.addEventListener("click", () => {
    if (!activeAudio) return;
    stoppedAudio = activeAudio;
    activeAudio.pause();
    activeAudio.currentTime = 0;
    setStatus("Stopped");
    updateControls();
  });
  speedSelect.addEventListener("change", () => {
    const playbackRate = Number(speedSelect.value);
    getTracks().forEach(({ audio }) => { audio.playbackRate = playbackRate; });
  });
  updateControls();
}

async function loadDetail(id) {
  elements.detailContent.querySelectorAll(".track-audio").forEach((audio) => audio.pause());
  elements.detailContent.innerHTML = '<div class="empty-state">Loading playlist…</div>';
  try {
    const playlist = await api(`/playlists/${id}/`);
    const tracks = await api(`/playlists/${id}/tracks/`);
    const isOwner = playlist.owner_id === currentUser.id;
    elements.detailContent.replaceChildren();

    const header = document.createElement("div");
    header.className = "detail-header";
    header.innerHTML = `
      ${playlist.artwork_url ? `<img class="detail-art" src="${escapeHtml(playlist.artwork_url)}" alt="Cover artwork for ${escapeHtml(playlist.name)}">` : ""}
      <div class="detail-copy"><p class="eyebrow">${playlist.is_public ? "Public playlist" : "Private playlist"}</p>
      <h2>${escapeHtml(playlist.name)}</h2>
      <p class="detail-description">${tracks.length} tracks · ${playlist.follower_count} followers</p></div>
      <div class="detail-actions">
        ${isOwner ? `<button class="button button-quiet toggle-visibility">${playlist.is_public ? "Make private" : "Make public"}</button>` : ""}
        ${playlist.is_public && !isOwner ? `<button class="button ${playlist.is_following ? "button-quiet" : "button-primary"} detail-follow" type="button" aria-pressed="${playlist.is_following}">${playlist.is_following ? "Following · Unfollow" : "＋ Follow mix"}</button>` : ""}
      </div>`;
    header.querySelector(".toggle-visibility")?.addEventListener("click", async () => {
      try {
        await api(`/playlists/${id}/`, {
          method: "PATCH",
          body: JSON.stringify({ is_public: !playlist.is_public })
        });
        await loadDetail(id);
      } catch (error) {
        showNotice(elements.detailContent.querySelector(".notice"), error.message, "error");
      }
    });
    header.querySelector(".detail-follow")?.addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      try {
        await api(`/playlists/${id}/follow/`, {
          method: playlist.is_following ? "DELETE" : "POST"
        });
        await loadDetail(id);
      } catch (error) {
        showNotice(elements.detailContent.querySelector(".notice"), error.message, "error");
      } finally {
        button.disabled = false;
      }
    });
    elements.detailContent.append(header);

    if (isOwner) {
      const artworkForm = document.createElement("form");
      artworkForm.className = "artwork-form";
      artworkForm.innerHTML = `
        <label>Playlist cover<input name="artwork_file" type="file" accept="image/jpeg,image/png,image/webp"></label>
        <button class="button button-quiet" type="submit">${playlist.artwork_url ? "Replace cover" : "Upload cover"}</button>
        ${playlist.artwork_url ? '<button class="text-button remove-artwork" type="button">Remove cover</button>' : ""}`;
      artworkForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const file = artworkForm.elements.artwork_file.files[0];
        if (!file) {
          showNotice(elements.detailContent.querySelector(".notice"), "Choose an image to upload.", "error");
          return;
        }
        const submitButton = artworkForm.querySelector('[type="submit"]');
        const body = new FormData();
        body.append("artwork_file", file);
        submitButton.disabled = true;
        try {
          await api(`/playlists/${id}/artwork/`, { method: "POST", body });
          await loadDetail(id);
        } catch (error) {
          showNotice(elements.detailContent.querySelector(".notice"), error.message, "error");
          submitButton.disabled = false;
        }
      });
      artworkForm.querySelector(".remove-artwork")?.addEventListener("click", async () => {
        try {
          await api(`/playlists/${id}/artwork/`, { method: "DELETE" });
          await loadDetail(id);
        } catch (error) {
          showNotice(elements.detailContent.querySelector(".notice"), error.message, "error");
        }
      });
      elements.detailContent.append(artworkForm);
    }

    const trackHeading = document.createElement("div");
    trackHeading.className = "track-heading";
    trackHeading.innerHTML = `<h3>Track list</h3><span class="muted">${isOwner ? "Drag tracks to change the order" : "In listening order"}</span>`;
    elements.detailContent.append(trackHeading);

    const list = document.createElement("ol");
    list.className = "track-list";
    tracks.forEach((track, index) => list.append(makeTrackRow(track, index, isOwner)));
    if (!tracks.length) {
      const empty = document.createElement("li");
      empty.className = "empty-state";
      empty.textContent = "This playlist is waiting for its first track.";
      list.append(empty);
    }
    if (isOwner) setupReordering(list, id);
    elements.detailContent.append(list);

    const notice = document.createElement("p");
    notice.className = "notice";
    notice.setAttribute("role", "status");
    elements.detailContent.append(notice);
    setupPlaylistPlayer(list, notice);

    if (isOwner) {
      const form = document.createElement("form");
      form.className = "track-form";
      form.innerHTML = `
        <label>Track title<input name="title" maxlength="200" required placeholder="Song title"></label>
        <label>External link (optional)<input name="url" type="url" maxlength="2048" placeholder="https://…"></label>
        <label>Audio file (optional)<input name="audio_file" type="file" accept="audio/*"></label>
        <button class="button button-primary" type="submit">Add track</button>`;
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const values = new FormData(form);
        const url = String(values.get("url") || "").trim();
        const audioFile = values.get("audio_file");
        if (!url && !(audioFile instanceof File && audioFile.size > 0)) {
          showNotice(notice, "Add an external link or choose an audio file.", "error");
          return;
        }
        const body = new FormData();
        body.append("title", values.get("title"));
        if (url) body.append("url", url);
        if (audioFile instanceof File && audioFile.size > 0) {
          body.append("audio_file", audioFile);
        }
        const submitButton = form.querySelector('[type="submit"]');
        submitButton.disabled = true;
        submitButton.textContent = "Adding…";
        try {
          await api(`/playlists/${id}/tracks/`, {
            method: "POST",
            body
          });
          await loadDetail(id);
        } catch (error) {
          showNotice(notice, error.message, "error");
        } finally {
          submitButton.disabled = false;
          submitButton.textContent = "Add track";
        }
      });
      elements.detailContent.append(form);
      const removePlaylist = document.createElement("button");
      removePlaylist.className = "text-button";
      removePlaylist.textContent = "Delete playlist";
      removePlaylist.addEventListener("click", async () => {
        if (!window.confirm("Delete this playlist and all its tracks?")) return;
        try {
          await api(`/playlists/${id}/`, { method: "DELETE" });
          location.hash = "#home";
        } catch (error) {
          showNotice(notice, error.message, "error");
        }
      });
      elements.detailContent.append(removePlaylist);
    }
  } catch (error) {
    elements.detailContent.innerHTML = "";
    const message = document.createElement("div");
    message.className = "empty-state";
    message.textContent = error.status === 404
      ? "Playlist not found, or it is private and you do not have access."
      : error.message;
    elements.detailContent.append(message);
  }
}

function setupReordering(list, playlistId) {
  let dragged = null;
  list.addEventListener("dragstart", (event) => {
    if (event.target.closest("button, a, input, audio, label")) return;
    const row = event.target.closest(".track-row");
    if (!row) return;
    dragged = row;
    row.classList.add("dragging");
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", row.dataset.id);
  });
  list.addEventListener("dragend", () => {
    dragged?.classList.remove("dragging");
    list.querySelectorAll(".drag-over").forEach((row) => row.classList.remove("drag-over"));
    dragged = null;
  });
  list.addEventListener("dragover", (event) => {
    event.preventDefault();
    const target = event.target.closest(".track-row");
    if (!target || target === dragged) return;
    target.classList.add("drag-over");
    const bounds = target.getBoundingClientRect();
    list.insertBefore(dragged, event.clientY < bounds.top + bounds.height / 2 ? target : target.nextSibling);
  });
  list.addEventListener("dragleave", (event) => event.target.closest(".track-row")?.classList.remove("drag-over"));
  list.addEventListener("drop", async (event) => {
    event.preventDefault();
    list.querySelectorAll(".drag-over").forEach((row) => row.classList.remove("drag-over"));
    const notice = elements.detailContent.querySelector(".notice");
    const trackIds = [...list.querySelectorAll(".track-row")].map((row) => row.dataset.id);
    try {
      await api(`/playlists/${playlistId}/tracks/reorder/`, {
        method: "PATCH",
        body: JSON.stringify({ track_ids: trackIds })
      });
      showNotice(notice, "Track order saved.", "success");
      [...list.querySelectorAll(".track-number")].forEach((number, index) => {
        number.textContent = String(index + 1).padStart(2, "0");
      });
    } catch (error) {
      showNotice(notice, error.message, "error");
      await loadDetail(playlistId);
    }
  });
}

async function loadAnalytics() {
  showNotice(elements.analyticsMessage);
  elements.analyticsGrid.innerHTML = '<div class="empty-state">Loading favorites…</div>';
  elements.analyticsGrid.setAttribute("aria-busy", "true");
  try {
    const result = await api("/analytics/most-followed/");
    renderCards(
      elements.analyticsGrid,
      result.results,
      "No followed playlists yet.",
      elements.analyticsMessage
    );
  } catch (error) {
    elements.analyticsGrid.replaceChildren();
    showNotice(elements.analyticsMessage, error.message, "error");
  } finally {
    elements.analyticsGrid.setAttribute("aria-busy", "false");
  }
}

async function loadMostPlayed(page = 1) {
  mostPlayedPage = page;
  elements.mostPlayedList.querySelectorAll(".track-audio").forEach((audio) => audio.pause());
  elements.mostPlayedList.setAttribute("aria-busy", "true");
  elements.mostPlayedList.replaceChildren();
  elements.mostPlayedPagination.replaceChildren();
  showNotice(elements.mostPlayedMessage);
  try {
    const result = await api(`/analytics/most-played/?page=${page}`);
    if (!result.results.length) {
      const empty = document.createElement("li");
      empty.className = "empty-state";
      empty.textContent = "No counted plays yet. Listen to a track in this app for at least 30 seconds.";
      elements.mostPlayedList.append(empty);
      return;
    }
    result.results.forEach((track, index) => {
      elements.mostPlayedList.append(
        makeTrackRow(track, (page - 1) * 10 + index, false)
      );
    });
    setupPlaylistPlayer(elements.mostPlayedList, elements.mostPlayedMessage);
    if (result.previous) {
      const previous = document.createElement("button");
      previous.className = "button button-quiet";
      previous.textContent = "← Previous";
      previous.addEventListener("click", () => loadMostPlayed(page - 1));
      elements.mostPlayedPagination.append(previous);
    }
    if (result.next) {
      const next = document.createElement("button");
      next.className = "button button-quiet";
      next.textContent = "Next →";
      next.addEventListener("click", () => loadMostPlayed(page + 1));
      elements.mostPlayedPagination.append(next);
    }
  } catch (error) {
    showNotice(elements.mostPlayedMessage, error.message, "error");
  } finally {
    elements.mostPlayedList.setAttribute("aria-busy", "false");
  }
}

function renderRoute() {
  document.querySelectorAll(".track-audio").forEach((audio) => audio.pause());
  const route = location.hash.slice(1) || "home";
  elements.hero.hidden = route !== "home";
  elements.navigation.querySelectorAll("a").forEach((link) => {
    if (
      link.hash === `#${route}`
      || (route.startsWith("playlist/") && link.hash === "#home")
    ) {
      link.setAttribute("aria-current", "page");
    } else link.removeAttribute("aria-current");
  });
  elements.homeView.hidden = route !== "home";
  elements.detailView.hidden = !route.startsWith("playlist/");
  elements.analyticsView.hidden = route !== "analytics";
  elements.mostPlayedView.hidden = route !== "most-played";
  if (route === "home") loadPlaylists(currentPage);
  else if (route === "analytics") loadAnalytics();
  else if (route === "most-played") loadMostPlayed(mostPlayedPage);
  else if (route.startsWith("playlist/")) loadDetail(route.split("/")[1]);
}

function setAuthenticated(user) {
  currentUser = user;
  elements.accountLabel.hidden = !user;
  if (!user) {
    isSignup = false;
    elements.authForm.reset();
    elements.authHeading.textContent = "Welcome back";
    elements.authSubmit.textContent = "Sign in";
    elements.authMode.textContent = "New here? Create an account";
    elements.authPassword.autocomplete = "current-password";
    showNotice(elements.authMessage);
  }
  elements.navigation.hidden = !user;
  elements.authPanel.hidden = Boolean(user);
  elements.appPanel.hidden = !user;
  elements.signout.hidden = !user;
  elements.accountAvatar.hidden = !user;
  elements.accountAvatar.replaceChildren();
  if (user?.avatar_url) {
    const image = document.createElement("img");
    image.src = user.avatar_url;
    image.alt = "";
    elements.accountAvatar.append(image);
  } else {
    elements.accountAvatar.textContent = user?.email?.[0]?.toUpperCase() || "";
  }
  elements.avatarUploadLabel.hidden = !user;
  elements.removeAvatar.hidden = !user?.avatar_url;
  elements.accountLabel.textContent = user?.email || "";
  if (user) renderRoute();
}

elements.authMode.addEventListener("click", () => {
  isSignup = !isSignup;
  elements.authHeading.textContent = isSignup ? "Create your account" : "Welcome back";
  elements.authSubmit.textContent = isSignup ? "Sign up" : "Sign in";
  elements.authMode.textContent = isSignup ? "Already a member? Sign in" : "New here? Create an account";
  elements.authPassword.autocomplete = isSignup ? "new-password" : "current-password";
  showNotice(elements.authMessage);
});

elements.authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submitButton = elements.authSubmit;
  const originalLabel = isSignup ? "Sign up" : "Sign in";
  submitButton.disabled = true;
  elements.authMode.disabled = true;
  submitButton.textContent = isSignup ? "Creating account…" : "Signing in…";
  showNotice(elements.authMessage, isSignup ? "Creating your account…" : "Signing in…");
  try {
    const result = await api(isSignup ? "/auth/register/" : "/auth/login/", {
      method: "POST",
      authenticated: false,
      body: JSON.stringify({
        email: elements.authEmail.value,
        password: elements.authPassword.value
      })
    });
    accessToken = result.access_token;
    localStorage.setItem(tokenStorageKey, accessToken);
    setAuthenticated(result.user);
  } catch (error) {
    showNotice(elements.authMessage, error.message, "error");
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = isSignup ? "Sign up" : originalLabel;
    elements.authMode.disabled = false;
  }
});

elements.signout.addEventListener("click", () => {
  accessToken = null;
  localStorage.removeItem(tokenStorageKey);
  setAuthenticated(null);
});

elements.avatarUpload.addEventListener("change", async () => {
  const file = elements.avatarUpload.files[0];
  if (!file) return;
  const body = new FormData();
  body.append("avatar_file", file);
  try {
    setAuthenticated(await api("/auth/me/avatar/", { method: "POST", body }));
    showNotice(elements.accountMessage, "Avatar updated.", "success");
  } catch (error) {
    showNotice(elements.accountMessage, error.message, "error");
  } finally {
    elements.avatarUpload.value = "";
  }
});

elements.removeAvatar.addEventListener("click", async () => {
  try {
    await api("/auth/me/avatar/", { method: "DELETE" });
    setAuthenticated({ ...currentUser, avatar_url: null });
    showNotice(elements.accountMessage, "Avatar removed.", "success");
  } catch (error) {
    showNotice(elements.accountMessage, error.message, "error");
  }
});

elements.showCreate.addEventListener("click", () => {
  elements.createForm.hidden = !elements.createForm.hidden;
  if (!elements.createForm.hidden) elements.playlistName.focus();
});
elements.cancelCreate.addEventListener("click", () => { elements.createForm.hidden = true; });
elements.createForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submitButton = elements.createForm.querySelector('[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = "Creating…";
  try {
    const body = new FormData();
    body.append("name", elements.playlistName.value);
    body.append("is_public", String(elements.playlistPublic.checked));
    if (elements.createForm.elements.artwork_file.files[0]) {
      body.append("artwork_file", elements.createForm.elements.artwork_file.files[0]);
    }
    const playlist = await api("/playlists/", {
      method: "POST",
      body
    });
    elements.createForm.reset();
    elements.createForm.hidden = true;
    location.hash = `#playlist/${playlist.id}`;
  } catch (error) {
    showNotice(elements.homeMessage, error.message, "error");
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Create playlist";
  }
});

window.addEventListener("hashchange", renderRoute);

elements.searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const search = elements.searchInput.value.trim();
  loadPlaylists(1, search);
});

elements.clearSearch.addEventListener("click", () => {
  elements.searchInput.value = "";
  elements.clearSearch.hidden = true;
  loadPlaylists(1, "");
  elements.searchInput.focus();
});

if (!apiBaseUrl) {
  showNotice(elements.authMessage, "Set API_BASE_URL in frontend/.env.local, then rebuild the frontend.", "error");
  elements.accountLabel.textContent = "Setup required";
  elements.authPanel.hidden = false;
} else {
  if (accessToken) {
    api("/auth/me/").then(setAuthenticated).catch((error) => {
      accessToken = null;
      localStorage.removeItem(tokenStorageKey);
      setAuthenticated(null);
      showNotice(
        elements.authMessage,
        error.status === 401 ? "Your session expired. Please sign in again." : error.message,
        "error"
      );
    });
  } else {
    setAuthenticated(null);
  }
}
