const state = {
  mediaStream: null,
  allPlants: [],
  membershipPlans: [],
  authToken: localStorage.getItem("aeroveda_token") || "",
  currentUser: null,
};

function qs(id) {
  return document.getElementById(id);
}

function authHeaders() {
  return state.authToken ? { Authorization: `Bearer ${state.authToken}` } : {};
}

function pageName() {
  return document.body.dataset.page || "home";
}

function selected(selector) {
  return document.querySelector(selector);
}

function setText(id, value) {
  const node = qs(id);
  if (node) {
    node.textContent = value;
  }
}

function setHTML(id, value) {
  const node = qs(id);
  if (node) {
    node.innerHTML = value;
  }
}

function formatPlanLabel(user) {
  return user && user.plan_details ? user.plan_details.label : user?.plan || "Guest";
}

function isPremiumUser() {
  return Boolean(state.currentUser?.plan_details?.premium);
}

function renderList(title, items) {
  if (!items || !items.length) {
    return "";
  }

  return `
    <div class="detail-block">
      <strong>${title}</strong>
      <p>${items.join(", ")}</p>
    </div>
  `;
}

function plantLink(plant) {
  return `/plant?id=${plant.id}`;
}

function renderPlantCard(plant, compact = false) {
  return `
    <article class="plant-card ${compact ? "compact" : ""}">
      <a class="card-link-wrap" href="${plantLink(plant)}">
        ${plant.sample_image_url ? `<img class="plant-thumb" src="${plant.sample_image_url}" alt="${plant.name}" />` : ""}
      </a>
      <div class="plant-card-body">
        <div class="plant-card-top">
          <span class="taxonomy-chip">Ayurveda</span>
          ${plant.plant_code ? `<span class="code-chip">${plant.plant_code}</span>` : ""}
        </div>
        <h3><a class="content-link" href="${plantLink(plant)}">${plant.name}</a></h3>
        <p class="scientific-name">${plant.scientific_name}</p>
        ${compact ? "" : `<p class="plant-description">${plant.description}</p>`}
        <div class="chip-row">
          ${(plant.diseases || []).slice(0, 3).map((item) => `<span class="chip">${item}</span>`).join("")}
        </div>
        ${compact ? "" : renderList("Preparation", plant.how_to_prepare)}
        ${compact ? "" : renderList("First Aid", plant.first_aid)}
        <div class="card-footer-link">
          <a class="content-link" href="${plantLink(plant)}">Open Details</a>
        </div>
      </div>
    </article>
  `;
}

function renderResults(containerId, plants, emptyMessage, compact = false) {
  const container = qs(containerId);
  if (!container) {
    return;
  }

  if (!plants.length) {
    container.innerHTML = `<div class="empty-state">${emptyMessage}</div>`;
    return;
  }

  container.innerHTML = plants.map((plant) => renderPlantCard(plant, compact)).join("");
}

function renderPricingCards(plans) {
  const grid = qs("pricingGrid");
  if (!grid) {
    return;
  }

  grid.innerHTML = plans
    .map((plan) => {
      const isFeatured = plan.code === "pro_2m";
      return `
        <article class="pricing-card ${isFeatured ? "featured-plan" : ""}">
          <div class="pricing-top">
            <span class="taxonomy-chip">${plan.premium ? "Premium" : "Starter"}</span>
            ${isFeatured ? `<span class="code-chip">Popular</span>` : ""}
          </div>
          <h3>${plan.label}</h3>
          <p class="pricing-description">${plan.description}</p>
          <div class="price-line">
            <strong>${plan.price_inr === 0 ? "Free" : `₹${plan.price_inr}`}</strong>
            <span>${plan.duration_months ? `${plan.duration_months} month${plan.duration_months > 1 ? "s" : ""}` : "No expiry"}</span>
          </div>
          <div class="pricing-features">
            ${plan.features.map((feature) => `<span class="chip">${feature}</span>`).join("")}
          </div>
          <button class="solid-btn full-width plan-select-btn" data-plan-code="${plan.code}">
            ${plan.code === "free" ? "Start Free" : "Choose Plan"}
          </button>
        </article>
      `;
    })
    .join("");
}

function renderPremiumOverview(payload) {
  const featureList = qs("premiumFeatureList");
  const overview = qs("premiumOverview");
  if (!featureList || !overview) {
    return;
  }

  featureList.innerHTML = (payload.member_features || []).map((item) => `<span class="chip">${item}</span>`).join("");
  const data = payload.overview || {};
  overview.innerHTML = `
    <div class="premium-overview-copy">
      <p class="section-label">Regimen Snapshot</p>
      <h3>${data.summary || "Premium insight ready."}</h3>
      <div class="premium-metrics">
        <div class="premium-metric">
          <strong>${data.regimen_window || "7 to 14 days"}</strong>
          <span>Review Window</span>
        </div>
        <div class="premium-metric">
          <strong>${data.risk_level || "Moderate"}</strong>
          <span>Risk Level</span>
        </div>
      </div>
    </div>
  `;
}

function renderPremiumResults(payload) {
  renderPremiumOverview(payload);
  setHTML(
    "premiumResults",
    (payload.insights || []).length
      ? payload.insights
          .map(
            (item) => `
              <article class="premium-insight-card">
                <div class="plant-card-top">
                  <span class="taxonomy-chip">Confidence ${item.confidence_score}%</span>
                  <span class="code-chip">${item.best_window}</span>
                </div>
                <h3>${item.title}</h3>
                <p class="scientific-name">${item.scientific_name}</p>
                ${renderList("Why It Matches", item.why_it_matches)}
                ${renderList("Care Plan", item.care_plan)}
                ${renderList("Pairing Intelligence", item.pairing_match)}
                ${renderList("Treatment Timeline", item.timeline)}
                ${renderList("Risk Note", item.risk_note)}
              </article>
            `
          )
          .join("")
      : `<div class="empty-state">No premium insights were generated.</div>`
  );
}

function setAuthMessage(message, isError = false) {
  const messageNode = qs("authMessage");
  if (!messageNode) {
    return;
  }
  messageNode.textContent = message;
  messageNode.classList.toggle("error", isError);
}

function showAuthTab(mode) {
  const loginMode = mode === "login";
  qs("loginTabBtn")?.classList.toggle("active", loginMode);
  qs("registerTabBtn")?.classList.toggle("active", !loginMode);
  qs("loginForm")?.classList.toggle("hidden", !loginMode);
  qs("registerForm")?.classList.toggle("hidden", loginMode);
  setAuthMessage("");
}

function openModal(mode = "login") {
  qs("authModal")?.classList.remove("hidden");
  showAuthTab(mode);
}

function closeModal() {
  qs("authModal")?.classList.add("hidden");
  setAuthMessage("");
}

function updateAuthUI() {
  const userBadge = qs("userBadge");
  const loginBtn = qs("loginOpenBtn");
  const registerBtn = qs("registerOpenBtn");
  const premiumStatus = qs("premiumStatus");
  const adminPanel = qs("adminPanel");
  const adminLink = qs("navAdminLink");
  const planSummary = qs("currentPlanSummary");

  if (state.currentUser) {
    if (userBadge) {
      userBadge.textContent = `${state.currentUser.name} · ${state.currentUser.role} · ${formatPlanLabel(state.currentUser)}`;
      userBadge.classList.remove("hidden");
    }
    if (loginBtn) {
      loginBtn.textContent = "Log Out";
    }
    if (registerBtn) {
      registerBtn.textContent = isPremiumUser() ? "Member Active" : "View Plans";
    }
    if (premiumStatus) {
      premiumStatus.textContent = isPremiumUser() ? `${state.currentUser.plan_details.label} Active` : "Premium Locked";
    }
    if (adminPanel) {
      adminPanel.classList.toggle("hidden", state.currentUser.role !== "admin");
    }
    if (adminLink) {
      adminLink.classList.toggle("hidden", state.currentUser.role !== "admin");
    }
    if (planSummary) {
      planSummary.textContent = isPremiumUser()
        ? `${state.currentUser.plan_details.label} until ${new Date(state.currentUser.membership_ends_at).toLocaleDateString()}`
        : "You are currently on the Free Explorer plan.";
    }
  } else {
    userBadge?.classList.add("hidden");
    if (loginBtn) {
      loginBtn.textContent = "Log In";
    }
    if (registerBtn) {
      registerBtn.textContent = "Get Started";
    }
    if (premiumStatus) {
      premiumStatus.textContent = "Premium Locked";
    }
    adminPanel?.classList.add("hidden");
    adminLink?.classList.add("hidden");
    if (planSummary) {
      planSummary.textContent = "Log in to manage your membership.";
    }
  }
}

async function fetchPlants() {
  const response = await fetch("/api/plants");
  const data = await response.json();
  state.allPlants = data.plants || [];

  setText("classCount", String(state.allPlants.length));
  setText(
    "imageCount",
    String(state.allPlants.reduce((total, plant) => total + (plant.image_count || 0), 0))
  );

  const featured = state.allPlants.find((plant) => plant.name.toLowerCase().includes("tulsi")) || state.allPlants[0];
  if (featured) {
    const heroImage = qs("heroPreviewImage");
    if (heroImage) {
      heroImage.src = featured.sample_image_url || "";
    }
    setText("heroPreviewTitle", featured.name);
    setText("heroPreviewScientific", featured.scientific_name);
  }

  if (pageName() === "home") {
    renderResults("showcaseGrid", state.allPlants.slice(0, 3), "No plants available.", true);
  }
  if (pageName() === "plants") {
    renderResults("plantCatalog", state.allPlants, "No plants available.");
  }
}

async function fetchMembershipPlans() {
  const response = await fetch("/api/membership/plans");
  const data = await response.json();
  state.membershipPlans = data.plans || [];
  renderPricingCards(state.membershipPlans);
}

async function fetchCurrentUser() {
  if (!state.authToken) {
    state.currentUser = null;
    updateAuthUI();
    return;
  }

  const response = await fetch("/api/auth/me", { headers: authHeaders() });
  if (!response.ok) {
    state.authToken = "";
    state.currentUser = null;
    localStorage.removeItem("aeroveda_token");
    updateAuthUI();
    return;
  }

  const data = await response.json();
  state.currentUser = data.user;
  updateAuthUI();
}

async function runPlantSearch(queryOverride = "") {
  const input = qs("plantInput");
  const heroInput = qs("heroPlantInput");
  const query = (queryOverride || input?.value || heroInput?.value || "").trim();
  if (input) input.value = query;
  if (heroInput) heroInput.value = query;

  if (!qs("plantResults")) {
    if (query) {
      window.location.href = `/plants?q=${encodeURIComponent(query)}`;
    } else {
      window.location.href = "/plants";
    }
    return;
  }

  if (!query) {
    renderResults("plantResults", [], "Enter a plant name, local name, scientific name, or code.");
    return;
  }

  const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
  const data = await response.json();
  renderResults("plantResults", data.results || [], "No matching plants were found.");
}

async function runProblemSearch() {
  const input = qs("problemInput");
  const query = (input?.value || "").trim();
  if (!qs("problemResults")) {
    if (query) {
      window.location.href = `/problems?q=${encodeURIComponent(query)}`;
    } else {
      window.location.href = "/problems";
    }
    return;
  }

  if (!query) {
    renderResults("problemResults", [], "Describe the disease or problem you are facing.");
    return;
  }

  const response = await fetch(`/api/problems?q=${encodeURIComponent(query)}`);
  const data = await response.json();
  renderResults("problemResults", data.results || [], "No matching medicinal suggestions were found.");
}

function renderIdentifyResult(payload) {
  const plant = payload.plant || {};
  setHTML(
    "identifyResults",
    `
      <article class="premium-insight-card">
        ${plant.sample_image_url ? `<img class="plant-thumb" src="${plant.sample_image_url}" alt="${plant.name}" />` : ""}
        <h3>${payload.prediction}</h3>
        <p class="scientific-name">${plant.scientific_name || "Unknown scientific name"}</p>
        <p><strong>Prediction Confidence:</strong> ${((payload.confidence || 0) * 100).toFixed(0)}%</p>
        <p><strong>Health:</strong> ${payload.health_status}</p>
        <p><strong>Confidence:</strong> ${(payload.health_confidence * 100).toFixed(0)}%</p>
        <p>${payload.health_reason}</p>
        ${payload.alternatives && payload.alternatives.length
          ? renderList("Alternative Matches", payload.alternatives.map((item) => `${item.name} (${Math.max(1, Math.round((1 - item.score / 6) * 100))}%)`))
          : ""}
        ${renderList("Preparation", plant.how_to_prepare || [])}
        ${renderList("First Aid", plant.first_aid || [])}
        ${plant.id ? `<div class="card-footer-link"><a class="content-link" href="${plantLink(plant)}">Open Plant Page</a></div>` : ""}
      </article>
    `
  );
}

async function identifyBlob(blob, filename = "capture.png") {
  const formData = new FormData();
  formData.append("file", blob, filename);
  setHTML("identifyResults", `<div class="empty-state">Analyzing image...</div>`);

  const response = await fetch("/api/identify", { method: "POST", body: formData });
  if (!response.ok) {
    setHTML("identifyResults", `<div class="empty-state">Image identification failed.</div>`);
    return;
  }
  const data = await response.json();
  renderIdentifyResult(data);
}

async function startCamera() {
  if (state.mediaStream) return;
  try {
    state.mediaStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment" },
      audio: false,
    });
    const feed = qs("cameraFeed");
    if (feed) {
      feed.srcObject = state.mediaStream;
    }
  } catch {
    setHTML("identifyResults", `<div class="empty-state">Camera access was not available. You can still upload an image.</div>`);
  }
}

async function captureAndIdentify() {
  if (!state.mediaStream) {
    await startCamera();
    if (!state.mediaStream) return;
  }

  const feed = qs("cameraFeed");
  const canvas = qs("captureCanvas");
  if (!feed || !canvas) return;

  const width = feed.videoWidth || 640;
  const height = feed.videoHeight || 480;
  canvas.width = width;
  canvas.height = height;
  canvas.getContext("2d").drawImage(feed, 0, 0, width, height);
  canvas.toBlob((blob) => {
    if (blob) identifyBlob(blob, "live-capture.png");
  }, "image/png");
}

async function submitLogin(event) {
  event.preventDefault();
  const payload = {
    email: qs("loginEmail")?.value.trim() || "",
    password: qs("loginPassword")?.value || "",
  };

  const response = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    setAuthMessage(data.detail || "Login failed.", true);
    return;
  }

  state.authToken = data.token;
  state.currentUser = data.user;
  localStorage.setItem("aeroveda_token", state.authToken);
  updateAuthUI();
  closeModal();
  if (pageName() === "admin") {
    fetchAdminData();
  }
}

async function submitRegister(event) {
  event.preventDefault();
  const selectedPlan = selected('input[name="plan"]:checked');
  const payload = {
    name: qs("registerName")?.value.trim() || "",
    email: qs("registerEmail")?.value.trim() || "",
    password: qs("registerPassword")?.value || "",
    plan: selectedPlan ? selectedPlan.value : "free",
  };

  const response = await fetch("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    setAuthMessage(data.detail || "Registration failed.", true);
    return;
  }

  state.authToken = data.token;
  state.currentUser = data.user;
  localStorage.setItem("aeroveda_token", state.authToken);
  updateAuthUI();
  closeModal();
}

async function handleTopbarLogin() {
  if (!state.currentUser) {
    openModal("login");
    return;
  }

  await fetch("/api/auth/logout", { method: "POST", headers: authHeaders() });
  state.authToken = "";
  state.currentUser = null;
  localStorage.removeItem("aeroveda_token");
  updateAuthUI();
  setHTML("premiumResults", "");
}

function handleTopbarRegister() {
  if (state.currentUser) {
    window.location.href = "/membership";
    return;
  }
  openModal("register");
}

async function upgradeMembership(planCode) {
  if (!state.currentUser) {
    openModal("register");
    const option = selected(`input[name="plan"][value="${planCode}"]`);
    if (option) option.checked = true;
    return;
  }

  const response = await fetch("/api/auth/upgrade", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ plan: planCode }),
  });
  const data = await response.json();
  if (!response.ok) {
    setHTML("premiumResults", `<div class="empty-state">${data.detail || "Upgrade failed."}</div>`);
    return;
  }

  state.currentUser = data.user;
  updateAuthUI();
  setHTML("premiumResults", `<div class="empty-state">${data.message}</div>`);
}

async function runPremiumSearch() {
  const query = (qs("premiumInput")?.value || "").trim();
  if (!query) {
    setHTML("premiumResults", `<div class="empty-state">Enter a premium research query first.</div>`);
    return;
  }
  if (!state.currentUser) {
    setHTML("premiumResults", `<div class="empty-state">Log in to access member features.</div>`);
    openModal("login");
    return;
  }

  const response = await fetch(`/api/premium/insights?q=${encodeURIComponent(query)}`, {
    headers: authHeaders(),
  });
  const data = await response.json();
  if (!response.ok) {
    setHTML("premiumResults", `<div class="empty-state">${data.detail || "Premium membership required."}</div>`);
    return;
  }
  renderPremiumResults(data);
}

async function fetchPlantDetail() {
  const container = qs("plantDetail");
  if (!container) return;
  const params = new URLSearchParams(window.location.search);
  const plantId = params.get("id");
  if (!plantId) {
    container.innerHTML = `<div class="empty-state">No plant selected.</div>`;
    return;
  }

  const response = await fetch(`/api/plants/${encodeURIComponent(plantId)}`);
  const data = await response.json();
  if (!response.ok) {
    container.innerHTML = `<div class="empty-state">${data.detail || "Plant not found."}</div>`;
    return;
  }

  const plant = data.plant;
  container.innerHTML = `
    <section class="detail-hero">
      <div class="detail-copy">
        <div class="chip-row">
          <span class="taxonomy-chip">${plant.plant_code || "Dataset Class"}</span>
          <span class="chip">${plant.folder_name}</span>
        </div>
        <h1>${plant.name}</h1>
        <p class="hero-text">${plant.description}</p>
        <div class="chip-row">
          ${(plant.diseases || []).map((item) => `<span class="chip">${item}</span>`).join("")}
        </div>
      </div>
      <div class="detail-image-card">
        ${plant.sample_image_url ? `<img class="detail-image" src="${plant.sample_image_url}" alt="${plant.name}" />` : ""}
      </div>
    </section>
    <section class="detail-grid">
      <div class="glass-card">
        <p class="section-label">Scientific Name</p>
        <h3>${plant.scientific_name}</h3>
        <p class="scientific-name">${plant.hindi_name || ""} ${plant.punjabi_name ? `· ${plant.punjabi_name}` : ""}</p>
      </div>
      <div class="glass-card">
        <p class="section-label">Preparation</p>
        ${renderList("Methods", plant.how_to_prepare)}
      </div>
      <div class="glass-card">
        <p class="section-label">First Aid</p>
        ${renderList("Uses", plant.first_aid)}
      </div>
      <div class="glass-card">
        <p class="section-label">Instructions</p>
        ${renderList("Guidance", plant.specific_instructions)}
      </div>
    </section>
  `;
}

function renderAdminUsers(users) {
  const container = qs("adminUsers");
  if (!container) return;
  if (!users.length) {
    container.innerHTML = `<div class="empty-state">No users registered yet.</div>`;
    return;
  }

  const premiumPlans = state.membershipPlans.filter((plan) => plan.code !== "free");
  container.innerHTML = users
    .map(
      (user) => `
        <article class="admin-user-card">
          <div class="admin-user-header">
            <div>
              <h4>${user.name}</h4>
              <p>${user.email}</p>
            </div>
            <div class="chip-row">
              <span class="chip">${user.role}</span>
              <span class="chip">${formatPlanLabel(user)}</span>
              <span class="chip">${user.status}</span>
            </div>
          </div>
          <p class="scientific-name">${user.membership_ends_at ? `Active until ${new Date(user.membership_ends_at).toLocaleDateString()}` : "Free access"}</p>
          <div class="admin-actions">
            <button class="ghost-btn admin-action-btn" data-admin-plan="${user.id}" data-plan="free">Make Free</button>
            ${premiumPlans
              .map(
                (plan) => `<button class="ghost-btn admin-action-btn" data-admin-plan="${user.id}" data-plan="${plan.code}">${plan.label}</button>`
              )
              .join("")}
            <button class="ghost-btn admin-action-btn" data-admin-status="${user.id}" data-status="${user.status === "banned" ? "active" : "banned"}">
              ${user.status === "banned" ? "Unban User" : "Ban User"}
            </button>
          </div>
        </article>
      `
    )
    .join("");
}

function renderAdminSessions(sessions) {
  const container = qs("adminSessions");
  if (!container) return;
  if (!sessions.length) {
    container.innerHTML = `<div class="empty-state">No active user sessions right now.</div>`;
    return;
  }

  container.innerHTML = sessions
    .map(
      (session) => `
        <article class="admin-session-card">
          <h4>${session.name}</h4>
          <p>${session.email}</p>
          <div class="chip-row">
            <span class="chip">${session.role}</span>
            <span class="chip">${session.plan_details ? session.plan_details.label : session.plan}</span>
            <span class="chip">token ${session.token_preview}</span>
          </div>
          <p class="scientific-name">Logged in at ${new Date(session.logged_in_at).toLocaleString()}</p>
        </article>
      `
    )
    .join("");
}

async function fetchAdminData() {
  if (!state.currentUser || state.currentUser.role !== "admin") return;
  const [usersRes, sessionsRes] = await Promise.all([
    fetch("/api/admin/users", { headers: authHeaders() }),
    fetch("/api/admin/sessions", { headers: authHeaders() }),
  ]);

  if (!usersRes.ok || !sessionsRes.ok) {
    setHTML("adminUsers", `<div class="empty-state">Admin data could not be loaded.</div>`);
    return;
  }
  const usersData = await usersRes.json();
  const sessionsData = await sessionsRes.json();
  renderAdminUsers(usersData.users || []);
  renderAdminSessions(sessionsData.sessions || []);
}

async function updateUserPlan(userId, plan) {
  const response = await fetch(`/api/admin/users/${userId}/access`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ plan }),
  });
  if (response.ok) {
    fetchAdminData();
  }
}

async function updateUserStatus(userId, status) {
  const endpoint = status === "banned" ? "ban" : "unban";
  const response = await fetch(`/api/admin/users/${userId}/${endpoint}`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (response.ok) {
    fetchAdminData();
  }
}

function bindEvents() {
  qs("loginOpenBtn")?.addEventListener("click", handleTopbarLogin);
  qs("registerOpenBtn")?.addEventListener("click", handleTopbarRegister);
  qs("closeModalBtn")?.addEventListener("click", closeModal);
  qs("authModal")?.addEventListener("click", (event) => {
    if (event.target.dataset.closeModal === "true") closeModal();
  });
  qs("loginTabBtn")?.addEventListener("click", () => showAuthTab("login"));
  qs("registerTabBtn")?.addEventListener("click", () => showAuthTab("register"));
  qs("loginForm")?.addEventListener("submit", submitLogin);
  qs("registerForm")?.addEventListener("submit", submitRegister);

  qs("heroPlantSearchBtn")?.addEventListener("click", () => runPlantSearch(qs("heroPlantInput")?.value || ""));
  qs("plantSearchBtn")?.addEventListener("click", runPlantSearch);
  qs("problemSearchBtn")?.addEventListener("click", runProblemSearch);
  qs("premiumSearchBtn")?.addEventListener("click", runPremiumSearch);
  qs("loadShowcaseBtn")?.addEventListener("click", fetchPlants);
  qs("refreshAdminBtn")?.addEventListener("click", fetchAdminData);
  qs("startCameraBtn")?.addEventListener("click", startCamera);
  qs("captureBtn")?.addEventListener("click", captureAndIdentify);

  qs("imageUpload")?.addEventListener("change", (event) => {
    const file = event.target.files[0];
    if (file) identifyBlob(file, file.name);
  });

  qs("heroPlantInput")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") runPlantSearch(qs("heroPlantInput")?.value || "");
  });
  qs("plantInput")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") runPlantSearch();
  });
  qs("problemInput")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") runProblemSearch();
  });
  qs("premiumInput")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter") runPremiumSearch();
  });

  qs("pricingGrid")?.addEventListener("click", (event) => {
    const button = event.target.closest("[data-plan-code]");
    if (!button) return;
    const planCode = button.dataset.planCode;
    if (planCode === "free" && !state.currentUser) {
      openModal("register");
      return;
    }
    if (planCode !== "free") {
      upgradeMembership(planCode);
    }
  });

  qs("adminUsers")?.addEventListener("click", (event) => {
    const planButton = event.target.closest("[data-admin-plan]");
    if (planButton) {
      updateUserPlan(planButton.dataset.adminPlan, planButton.dataset.plan);
      return;
    }
    const statusButton = event.target.closest("[data-admin-status]");
    if (statusButton) {
      updateUserStatus(statusButton.dataset.adminStatus, statusButton.dataset.status);
    }
  });
}

async function initPage() {
  bindEvents();
  await Promise.all([fetchCurrentUser(), fetchMembershipPlans(), fetchPlants()]);

  const params = new URLSearchParams(window.location.search);
  const initialPlantQuery = params.get("q");

  if (pageName() === "plants") {
    renderResults("plantCatalog", state.allPlants, "No plants available.");
    if (initialPlantQuery) {
      const input = qs("plantInput");
      if (input) input.value = initialPlantQuery;
      runPlantSearch(initialPlantQuery);
    }
  }
  if (pageName() === "problems" && initialPlantQuery) {
    const input = qs("problemInput");
    if (input) input.value = initialPlantQuery;
    runProblemSearch();
  }
  if (pageName() === "plant") {
    fetchPlantDetail();
  }
  if (pageName() === "admin") {
    fetchAdminData();
  }
}

initPage();
