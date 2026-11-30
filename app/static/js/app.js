/**
 * NurseVoice Clinical Workspace Frontend Controller
 * Strictly implements Phase 2 voice ingestion, consent enforcement, and responsive UI.
 * Adheres to docs/design/SKILL.md Part B:
 * - Real draft copy, no banned filler words.
 * - Distinct Web Speech API mic controls vs Wispr Flow target.
 * - Strict consent gate before Mode 2 ingestion.
 * - Local synthetic demo loading.
 * - Meaningful loading, empty, and feedback states.
 */

const NurseVoice = (function () {
  "use strict";

  // Application State
  const state = {
    selectedPatientId: null,
    workflowMode: "quick_dictation",
    patientConsentGiven: false,
    isRecording: false,
    speechRecognition: null,
    timerInterval: null,
    recordingSeconds: 0,
    parsedSegments: [],
    currentDemoScenario: null,
    selectedWisprMeetingId: null,
    sourceVersion: 0
  };

  /**
   * Initialize Global Events and Components
   */
  function init() {
    initPatientDirectorySearch();
    initDocumentationWorkspace();
    initCookiePreferences();
  }

  /**
   * Cookie Preferences Dialog Handler
   */
  function initCookiePreferences() {
    const saveBtn = document.getElementById("saveCookiePreferencesBtn");
    const toggle = document.getElementById("functionalCookiesToggle");
    const alertBox = document.getElementById("cookiePreferenceSavedAlert");

    if (toggle) {
      const saved = localStorage.getItem("nursevoice_cookie_preferences");
      if (saved) {
        try {
          const parsed = JSON.parse(saved);
          toggle.checked = parsed.functional !== false;
        } catch (e) {
          toggle.checked = true;
        }
      }
    }

    if (saveBtn && toggle) {
      saveBtn.addEventListener("click", function () {
        const prefs = {
          essential: true,
          functional: toggle.checked,
          timestamp: new Date().toISOString()
        };
        localStorage.setItem("nursevoice_cookie_preferences", JSON.stringify(prefs));
        if (alertBox) {
          alertBox.classList.remove("d-none");
          setTimeout(function () {
            alertBox.classList.add("d-none");
            const modalEl = document.getElementById("cookiePreferencesModal");
            if (modalEl && window.bootstrap && window.bootstrap.Modal) {
              const modalInstance = window.bootstrap.Modal.getInstance(modalEl);
              if (modalInstance) modalInstance.hide();
            }
          }, 1200);
        }
      });
    }
  }

  /**
   * Dashboard: Patient Directory Real-Time Search Filter
   */
  function initPatientDirectorySearch() {
    const searchInput = document.getElementById("patientSearchInput");
    const tableBody = document.querySelector("#patientDirectoryTable tbody");
    const emptyNotice = document.getElementById("patientSearchEmpty");

    if (!searchInput || !tableBody) return;

    searchInput.addEventListener("input", function (e) {
      const query = e.target.value.trim().toLowerCase();
      const rows = tableBody.querySelectorAll(".patient-row");
      let visibleCount = 0;

      rows.forEach(function (row) {
        const searchText = row.getAttribute("data-search") || "";
        if (searchText.includes(query)) {
          row.classList.remove("d-none");
          visibleCount++;
        } else {
          row.classList.add("d-none");
        }
      });

      if (emptyNotice) {
        if (visibleCount === 0) {
          emptyNotice.classList.remove("d-none");
        } else {
          emptyNotice.classList.add("d-none");
        }
      }
    });
  }

  /**
   * Documentation Workspace: Patient Selection, Consent Gate & Dual Voice Modes
   */
  function initDocumentationWorkspace() {
    const patientSelect = document.getElementById("sessionPatientSelect");
    const modeSelect = document.getElementById("sessionWorkflowMode");
    const consentCheckbox = document.getElementById("patientConsentCheckbox");

    if (!patientSelect || !modeSelect) return;

    // Read URL Parameters (e.g. ?patient_id=1&mode=quick_dictation)
    const urlParams = new URLSearchParams(window.location.search);
    const paramPatientId = urlParams.get("patient_id");
    const paramMode = urlParams.get("mode");

    if (paramPatientId && !patientSelect.disabled) patientSelect.value = paramPatientId;
    if (!modeSelect.disabled && ["quick_dictation", "full_consultation"].includes(paramMode)) {
      modeSelect.value = paramMode;
    }
    updateClinicalContextBanner();
    state.workflowMode = modeSelect.value;

    function resetEncounter() {
      resetConsultation();
      if (state.speechRecognition) state.speechRecognition.abort();
      document.getElementById("quickDictationTextarea").value = "";
      document.getElementById("quickNoteSource").value = "manual_import";
      document.getElementById("wisprMeetingsList").replaceChildren();
      document.getElementById("syntheticScenariosContainer").replaceChildren();
      document.getElementById("submissionFeedbackAlert").classList.add("d-none");
      updateClinicalContextBanner();
      state.workflowMode = modeSelect.value;
      updateWorkflowModeView();
    }
    patientSelect.addEventListener("change", resetEncounter);
    modeSelect.addEventListener("change", resetEncounter);

    // Consent Checkbox Listener (Mandatory for Mode 2)
    if (consentCheckbox) {
      consentCheckbox.addEventListener("change", function () {
        state.patientConsentGiven = this.checked;
        const consentBox = document.getElementById("consentBox");
        const consentBadge = document.getElementById("consentBadge");
        const importBtn = document.getElementById("importConsultationBtn");

        if (this.checked) {
          consentBox.classList.add("consented");
          consentBadge.className = "nv-badge nv-badge-success";
          consentBadge.textContent = "Consent Confirmed";
          if (importBtn) importBtn.removeAttribute("disabled");
        } else {
          consentBox.classList.remove("consented");
          consentBadge.className = "nv-badge nv-badge-warning";
          consentBadge.textContent = "Pending Affirmation";
          if (importBtn) importBtn.setAttribute("disabled", "true");
        }
      });
    }

    // Initialize Subsystems
    initBrowserWebSpeech();
    initQuickDictationSubmission();
    initConsultationIngestion();

    // Trigger initial render
    updateWorkflowModeView();
  }

  /**
   * Updates Clinical Context Banner based on selected patient option data attributes
   */
  function updateClinicalContextBanner() {
    const patientSelect = document.getElementById("sessionPatientSelect");
    const banner = document.getElementById("clinicalContextBanner");
    if (!patientSelect || !banner) return;

    const opt = patientSelect.options[patientSelect.selectedIndex];
    if (!opt || !opt.value) {
      banner.classList.add("d-none");
      state.selectedPatientId = null;
      return;
    }

    state.selectedPatientId = parseInt(opt.value);
    banner.classList.remove("d-none");

    const avatar = document.getElementById("bannerAvatar");
    const nameEl = document.getElementById("bannerPatientName");
    const uidEl = document.getElementById("bannerPatientUid");
    const demoEl = document.getElementById("bannerDemographics");
    const condContainer = document.getElementById("bannerConditions");
    const algContainer = document.getElementById("bannerAllergies");

    const name = opt.getAttribute("data-name") || "Patient";
    const uid = opt.getAttribute("data-uid") || "";
    const demo = opt.getAttribute("data-demographics") || "";
    const conds = JSON.parse(opt.dataset.conditions || "[]") || [];
    const algs = JSON.parse(opt.dataset.allergies || "[]") || [];

    if (avatar) avatar.textContent = name.charAt(0);
    if (nameEl) nameEl.textContent = name;
    if (uidEl) uidEl.textContent = uid;
    if (demoEl) demoEl.textContent = demo;

    if (condContainer) {
      condContainer.innerHTML = conds.map(c => `<span class="nv-badge nv-badge-navy">${escapeHtml(c)}</span>`).join(" ");
    }

    if (algContainer) {
      if (algs.length && algs[0] !== "None Known") {
        algContainer.innerHTML = algs.map(a => `<span class="nv-badge nv-badge-critical"><i class="ph-bold ph-warning-circle"></i> ${escapeHtml(a)}</span>`).join(" ");
      } else {
        algContainer.innerHTML = `<span class="caption-5 text-muted">${algs.length ? "No Known Allergies" : "Allergies not recorded"}</span>`;
      }
    }
  }

  /**
   * Switches views between Mode 1 (Dictation) and Mode 2 (Full Consultation)
   */
  function updateWorkflowModeView() {
    const consentSection = document.getElementById("consentGateSection");
    const mode1Pane = document.getElementById("mode1QuickDictationPane");
    const mode2Pane = document.getElementById("mode2ConsultationPane");
    const activeBadge = document.getElementById("activeModeBadge");

    if (state.workflowMode === "quick_dictation") {
      if (consentSection) consentSection.classList.add("d-none");
      if (mode1Pane) mode1Pane.classList.remove("d-none");
      if (mode2Pane) mode2Pane.classList.add("d-none");
      if (activeBadge) {
        activeBadge.className = "nv-badge nv-badge-teal py-1 px-3";
        activeBadge.innerHTML = `<i class="ph-bold ph-waveform"></i> Mode 1: Quick Dictation`;
      }
    } else {
      // Mode 2: Full Consultation
      if (consentSection) consentSection.classList.remove("d-none");
      if (mode1Pane) mode1Pane.classList.add("d-none");
      if (mode2Pane) mode2Pane.classList.remove("d-none");
      if (activeBadge) {
        activeBadge.className = "nv-badge nv-badge-navy py-1 px-3";
        activeBadge.innerHTML = `<i class="ph-bold ph-chats-circle"></i> Mode 2: Full Consultation`;
      }
      // Load synthetic scenarios if not yet loaded
      loadSyntheticScenarios();
      checkWisprMcpStatus();
    }
  }

  /**
   * Mode 1: Central Voice Orb and Web Speech API Interaction (React Bits Inspired)
   */
  function initBrowserWebSpeech() {
    const orbBtn = document.getElementById("voiceOrbBtn");
    const orbContainer = document.getElementById("voiceOrbContainer");
    const orbTimer = document.getElementById("voiceOrbTimer");
    const orbIcon = document.getElementById("voiceOrbIcon");
    const statusHeadline = document.getElementById("voiceStatusHeadline");
    const statusSub = document.getElementById("voiceStatusSub");
    const eqStatus = document.getElementById("voiceEqualizerStatus");
    const textarea = document.getElementById("quickDictationTextarea");
    const langSelect = document.getElementById("micLanguageSelect");

    if (!orbBtn || !textarea) return;

    const source = document.getElementById("quickNoteSource");
    if ([...source.options].some(option => option.value === textarea.dataset.source)) {
      source.value = textarea.dataset.source;
    }
    textarea.addEventListener("input", () => {
      if (source.value === "web_speech") source.value = "manual_import";
    });
    document.getElementById("clearDictationBtn").addEventListener("click", () => {
      textarea.value = "";
      source.value = "manual_import";
    });
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      if (orbBtn) {
        orbBtn.classList.add("disabled");
        orbBtn.title = "Browser speech recognition not available. Use Wispr Flow desktop dictation.";
      }
      if (statusHeadline) statusHeadline.textContent = "Wispr Flow Desktop Dictation";
      if (statusSub) statusSub.textContent = "Focus the textarea below and dictate using Wispr Flow.";
      if (eqStatus) eqStatus.textContent = "Web Speech Unavailable";
      return;
    }

    const recognition = new SpeechRecognition();
    state.speechRecognition = recognition;
    let recordingVersion;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = langSelect ? langSelect.value : "en-IN";

    if (langSelect) {
      langSelect.addEventListener("change", function () {
        recognition.lang = this.value;
      });
    }

    recognition.onstart = function () {
      state.isRecording = true;
      state.recordingSeconds = 0;
      if (orbContainer) orbContainer.classList.add("is-listening");
      if (orbIcon) orbIcon.className = "ph-bold ph-stop text-white";
      if (statusHeadline) statusHeadline.textContent = "Listening to Visiting Nurse...";
      if (statusSub) statusSub.textContent = "Speak clinical vitals and procedures clearly. Tap to complete dictation.";
      if (eqStatus) eqStatus.textContent = "Listening Live";

      state.timerInterval = setInterval(function () {
        state.recordingSeconds++;
        const mins = String(Math.floor(state.recordingSeconds / 60)).padStart(2, "0");
        const secs = String(state.recordingSeconds % 60).padStart(2, "0");
        if (orbTimer) orbTimer.textContent = `${mins}:${secs}`;
      }, 1000);
    };

    recognition.onresult = function (event) {
      let finalTranscript = "";
      for (let i = event.resultIndex; i < event.results.length; ++i) {
        if (event.results[i].isFinal) {
          finalTranscript += event.results[i][0].transcript + " ";
        }
      }
      if (finalTranscript && recordingVersion === state.sourceVersion) {
        source.value = "web_speech";
        textarea.value = (textarea.value ? textarea.value.trim() + " " : "") + finalTranscript.trim();
        // Visual text reaction
        textarea.style.borderColor = "var(--nv-teal-500)";
        setTimeout(() => { textarea.style.borderColor = "var(--nv-border-strong)"; }, 600);
      }
    };

    recognition.onerror = function (event) {
      console.warn("Web Speech API error:", event.error);
      stopRecognition();
    };

    recognition.onend = function () {
      stopRecognition();
    };

    function stopRecognition() {
      state.isRecording = false;
      if (state.timerInterval) clearInterval(state.timerInterval);
      if (orbContainer) orbContainer.classList.remove("is-listening");
      if (orbIcon) orbIcon.className = "ph-bold ph-microphone text-teal";
      if (statusHeadline) statusHeadline.textContent = "Dictation Paused / Completed";
      if (statusSub) statusSub.textContent = "Review captured observations below and click Save Draft.";
      if (eqStatus) eqStatus.textContent = "Microphone Ready";
    }

    orbBtn.addEventListener("click", function () {
      if (!state.isRecording) {
        try {
          recordingVersion = state.sourceVersion;
          recognition.start();
        } catch (e) {
          console.error("Failed to start speech recognition:", e);
        }
      } else {
        recognition.stop();
      }
    });


  }

  /**
   * Mode 1: Submit Post-Visit Dictation Draft
   */
  function initQuickDictationSubmission() {
    const submitBtn = document.getElementById("submitQuickNoteBtn");
    const textarea = document.getElementById("quickDictationTextarea");

    if (!submitBtn || !textarea) return;

    submitBtn.addEventListener("click", async function () {
      const patientId = state.selectedPatientId;
      if (!patientId) {
        showFeedbackAlert("Please select a visiting patient before saving.", "warning");
        return;
      }

      const text = textarea.value.trim();
      const inputSource = document.getElementById("quickNoteSource").value;
      if (!text) {
        showFeedbackAlert("Please dictate or type nursing observations before saving.", "warning");
        return;
      }

      submitBtn.setAttribute("disabled", "true");
      submitBtn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Saving...`;

      try {
        // Step 1: Create Visit (mode: quick_dictation, consent: not_applicable)
        let visitData = {id: document.getElementById("sessionPatientSelect").dataset.visitId};
        if (!visitData.id) {
          const visitRes = await clinicalRequest("/api/visits", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              patient_id: patientId,
              mode: "quick_dictation",
              consent_status: "not_applicable"
            })
          });

          if (!visitRes.ok) {
            const errData = await visitRes.json();
            throw new Error(errData.detail || "Failed to create visit session.");
          }
          visitData = await visitRes.json();
        }

        // Step 2: Import raw transcript draft
        const txRes = await clinicalRequest("/api/transcripts/import", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            visit_id: visitData.id,
            raw_text: text,
            source: inputSource,
            speaker_segments: []
          })
        });

        if (!txRes.ok) {
          throw new Error("Failed to save transcript draft.");
        }

        // Step 3: Trigger Clinical Extraction immediately
        submitBtn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Extracting Vitals...`;
        const extractRes = await clinicalRequest(`/api/visits/${visitData.id}/extract`, { method: "POST" });
        if (extractRes.ok) {
          showFeedbackAlert(`Observations saved and clinical vitals extracted! Redirecting to review...`, "success");
          setTimeout(function () {
            window.location.href = `/visit/${visitData.id}/extraction`;
          }, 1200);
        } else {
          showFeedbackAlert(`Draft transcript saved for Visit #${visitData.id}.`, "success");
          setTimeout(function () {
            window.location.href = `/patient/${patientId}/history`;
          }, 1500);
        }

      } catch (err) {
        showFeedbackAlert(err.message, "danger");
      } finally {
        submitBtn.removeAttribute("disabled");
        submitBtn.innerHTML = `<i class="ph-bold ph-floppy-disk"></i> Save Draft Transcript`;
      }
    });
  }

  /**
   * Mode 2: Full Consultation Subsystem (Synthetic, Manual, Wispr MCP)
   */
  function resetConsultation() {
    state.sourceVersion++;
    state.currentDemoScenario = null;
    state.selectedWisprMeetingId = null;
    document.getElementById("manualTranscriptTextarea").value = "";
    document.getElementById("transcriptFileInput").value = "";
    parseManualDiarization("");
    resetConsent();
  }

  function resetConsent() {
    const consent = document.getElementById("patientConsentCheckbox");
    consent.checked = false;
    consent.dispatchEvent(new Event("change"));
  }

  function initConsultationIngestion() {
    const manualTextarea = document.getElementById("manualTranscriptTextarea");
    const fileInput = document.getElementById("transcriptFileInput");
    const importBtn = document.getElementById("importConsultationBtn");
    const refreshWisprBtn = document.getElementById("refreshWisprMeetingsBtn");

    document.getElementById("consultationIngestTabs").addEventListener("show.bs.tab", resetConsultation);
    // File Upload Handler
    if (fileInput && manualTextarea) {
      fileInput.addEventListener("change", function (e) {
        const file = e.target.files[0];
        if (!file) return;

        resetConsent();
        const version = ++state.sourceVersion;
        const reader = new FileReader();
        reader.onload = function (evt) {
          if (version !== state.sourceVersion) return;
          const content = evt.target.result;
          manualTextarea.value = content;
          parseManualDiarization(content);
        };
        reader.readAsText(file);
      });
    }

    // Manual Diarization Parsing Preview
    if (manualTextarea) {
      manualTextarea.addEventListener("input", function () {
        state.sourceVersion++;
        resetConsent();
        parseManualDiarization(this.value);
      });
    }

    // Refresh Wispr Meetings Handler
    if (refreshWisprBtn) {
      refreshWisprBtn.addEventListener("click", loadWisprMcpMeetings);
    }

    // Import Consultation Draft Button Handler
    if (importBtn) {
      importBtn.addEventListener("click", submitConsultationImport);
    }
  }

  /**
   * Parse manual text to preview speaker segments (preserves raw speaker labels verbatim)
   */
  function parseManualDiarization(text) {
    const previewBox = document.getElementById("transcriptPreviewBox");
    const container = document.getElementById("diarizationContainer");
    const countEl = document.getElementById("previewSegmentCount");

    if (!previewBox || !container) return;

    if (!text.trim()) {
      previewBox.classList.add("d-none");
      state.parsedSegments = [];
      return;
    }

    previewBox.classList.remove("d-none");
    const lines = text.split("\n").filter(l => l.trim().length > 0);
    const segments = [];

    lines.forEach(function (line) {
      const match = line.match(/^(Speaker\s*\d+|Nurse|Patient|Doctor):\s*(.*)$/i);
      if (match) {
        segments.push({
          speaker_raw: match[1].trim(),
          text: match[2].trim()
        });
      } else {
        segments.push({
          speaker_raw: "Speaker",
          text: line.trim()
        });
      }
    });

    state.parsedSegments = segments;
    if (countEl) countEl.textContent = `${segments.length} segments parsed`;

    container.innerHTML = segments.map(s => {
      const isSpk1 = /1|nurse/i.test(s.speaker_raw);
      const bubbleClass = isSpk1 ? "transcript-speaker-1" : "transcript-speaker-2";
      return `
        <div class="transcript-bubble ${bubbleClass}">
          <div class="caption-4 text-secondary fw-semibold">${escapeHtml(s.speaker_raw)}</div>
          <div class="body-6 text-navy">${escapeHtml(s.text)}</div>
        </div>
      `;
    }).join("");
  }

  /**
   * Load Synthetic Clinical Scenarios from server
   */
  async function loadSyntheticScenarios() {
    const container = document.getElementById("syntheticScenariosContainer");
    const patient = document.getElementById("sessionPatientSelect").selectedOptions[0];
    if (!container || !state.selectedPatientId) return;
    const patientId = state.selectedPatientId;

    try {
      const res = await clinicalRequest(`/api/wispr/demo-scenarios?patient_id=${patientId}`);
      if (!res.ok) throw new Error("Failed to load demo scenarios");
      const data = await res.json();
      if (state.selectedPatientId !== patientId) return;
      const scenarios = (data.scenarios || []).filter(scenario => scenario.patient_uid === patient.dataset.uid);

      if (!scenarios.length) {
        container.innerHTML = `<div class="col-12 text-muted">No demo scenarios available.</div>`;
        return;
      }

      container.innerHTML = scenarios.map(s => `
        <div class="col-md-6">
          <div class="p-3 border rounded-3 bg-white h-100 d-flex flex-column justify-content-between">
            <div>
              <div class="d-flex justify-content-between align-items-start mb-1">
                <span class="title-4 text-navy">${escapeHtml(s.title)}</span>
                <span class="nv-badge nv-badge-navy font-mono">${escapeHtml(s.id)}</span>
              </div>
              <div class="caption-4 text-muted mb-2">
                Patient: <strong>${escapeHtml(s.patient_name)}</strong> (${escapeHtml(s.patient_uid)})
              </div>
              <div class="caption-5 text-secondary mb-2">
                Language: ${escapeHtml(s.language)} &bull; ${Math.round(s.duration_seconds / 60)} mins
              </div>
              <p class="body-6 text-muted mb-3" style="font-size: 13px; max-height: 60px; overflow: hidden;">
                "${escapeHtml(s.raw_text.substring(0, 140))}..."
              </p>
            </div>
            <button type="button" class="nv-btn nv-btn-outline button-xsm w-100 select-scenario-btn" data-id="${escapeHtml(s.id)}">
              <i class="ph-bold ph-arrow-down-left"></i> Select This Scenario
            </button>
          </div>
        </div>
      `).join("");


      // Wire select buttons
      container.querySelectorAll(".select-scenario-btn").forEach(btn => {
        btn.addEventListener("click", function () {
          const demoId = this.getAttribute("data-id");
          const selectedScenario = scenarios.find(item => item.id === demoId);
          if (selectedScenario) {
            if (state.selectedPatientId !== patientId) return;
            resetConsultation();
            state.currentDemoScenario = selectedScenario;
            // Populate Diarization Preview
            parseManualDiarization(selectedScenario.raw_text);
            showFeedbackAlert(`Loaded synthetic scenario '${selectedScenario.title}'. Confirm patient consent above to save draft.`, "info");
          }
        });
      });

    } catch (e) {
      container.innerHTML = `<div class="col-12 text-danger small">Error loading scenarios: ${escapeHtml(e.message)}</div>`;
    }
  }

  /**
   * Check Wispr MCP Runtime Connectivity
   */
  async function checkWisprMcpStatus() {
    const statusMsg = document.getElementById("wisprStatusMessage");
    const statusBadge = document.getElementById("wisprStatusBadge");
    if (!statusMsg || !statusBadge) return;

    try {
      const res = await clinicalRequest("/api/wispr/status");
      const data = await res.json();
      if (data.connected) {
        statusBadge.className = "nv-badge nv-badge-success";
        statusBadge.textContent = "Authenticated";
        statusMsg.textContent = data.message || "Connected to Wispr MCP server.";
      } else {
        statusBadge.className = "nv-badge nv-badge-navy";
        statusBadge.textContent = "Offline";
        statusMsg.textContent = "Live meeting import is unavailable. You can enter a consented transcript manually.";
      }
    } catch (e) {
      statusBadge.className = "nv-badge nv-badge-warning";
      statusBadge.textContent = "Offline";
      statusMsg.textContent = "Wispr status check failed.";
    }
  }

  /**
   * Load Live Meetings from Wispr MCP
   */
  async function loadWisprMcpMeetings() {
    const listContainer = document.getElementById("wisprMeetingsList");
    if (!listContainer || !state.selectedPatientId) return;
    const patientId = state.selectedPatientId;

    listContainer.innerHTML = `<div class="text-muted caption-4"><span class="spinner-border spinner-border-sm me-2"></span> Querying meetings from Wispr MCP...</div>`;

    try {
      const res = await clinicalRequest(`/api/wispr/meetings?patient_id=${patientId}`);
      const data = await res.json();
      if (state.selectedPatientId !== patientId) return;
      const meetings = data.meetings || [];

      if (!meetings.length) {
        listContainer.innerHTML = `
          <div class="empty-state-card py-3">
            <span class="caption-4 text-muted">No live Wispr meetings found. Use the Synthetic Demo Scenarios tab to evaluate consultations.</span>
          </div>
        `;
        return;
      }

      listContainer.innerHTML = meetings.map(m => `
        <div class="p-2 border rounded-3 bg-white d-flex justify-content-between align-items-center">
          <div>
            <span class="body-4 text-navy d-block">${escapeHtml(m.title)}</span>
            <span class="caption-5 font-mono text-muted">ID: ${escapeHtml(m.id)}</span>
          </div>
          <button type="button" class="nv-btn nv-btn-outline button-xsm select-wispr-meeting-btn" data-id="${escapeHtml(m.id)}">
            Import
          </button>
        </div>
      `).join("");

      listContainer.querySelectorAll(".select-wispr-meeting-btn").forEach(btn => {
        btn.addEventListener("click", function () {
          const meetingId = this.getAttribute("data-id");
          if (state.selectedPatientId !== patientId) return;
          resetConsultation();
          state.selectedWisprMeetingId = meetingId;
          showFeedbackAlert(`Selected Wispr meeting ${meetingId}. Confirm consent above to proceed with import.`, "info");
        });
      });

    } catch (e) {
      listContainer.innerHTML = `<div class="text-danger small">Failed to load meetings: ${escapeHtml(e.message)}</div>`;
    }
  }

  /**
   * Submit Consultation Transcript Draft (Mode 2)
   */
  async function submitConsultationImport() {
    const patientId = state.selectedPatientId;
    if (!patientId) {
      showFeedbackAlert("Please select a visiting patient before importing consultation.", "warning");
      return;
    }

    if (!state.patientConsentGiven) {
      showFeedbackAlert("Clinical Patient Consent is strictly mandatory for full consultation import.", "danger");
      return;
    }

    const importBtn = document.getElementById("importConsultationBtn");

    const input = {
      source_type: "manual_import",
      raw_text: document.getElementById("manualTranscriptTextarea").value.trim(),
      speaker_segments: state.parsedSegments
    };
    if (state.currentDemoScenario) {
      input.source_type = "synthetic_demo";
      input.demo_id = state.currentDemoScenario.id;
    } else if (state.selectedWisprMeetingId) {
      input.source_type = "wispr_mcp";
      input.external_meeting_id = state.selectedWisprMeetingId;
    } else if (!input.raw_text) {
      showFeedbackAlert("Select a consultation or enter a transcript first.", "warning");
      return;
    }
    const version = state.sourceVersion;
    importBtn.setAttribute("disabled", "true");
    importBtn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Importing...`;

    try {
      // 1. Create Visit with consent_status = 'given'
      let visitData = {id: document.getElementById("sessionPatientSelect").dataset.visitId};
      if (!visitData.id) {
        const visitRes = await clinicalRequest("/api/visits", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            patient_id: patientId,
            mode: "full_consultation",
            consent_status: "given",
          })
        });

        if (!visitRes.ok) {
          const err = await visitRes.json();
          throw new Error(err.detail || "Failed to create visit session.");
        }
        visitData = await visitRes.json();
      }

      // 2. Import Transcript Draft via /api/wispr/import-consultation
      if (state.sourceVersion !== version || !state.patientConsentGiven) {
        throw new Error("The consultation changed. Review it and confirm consent again.");
      }
      const payload = {...input, visit_id: visitData.id};
      const importRes = await clinicalRequest("/api/wispr/import-consultation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      if (!importRes.ok) {
        const err = await importRes.json();
        throw new Error(err.detail || "Failed to import consultation transcript.");
      }

      // Step 3: Trigger Clinical Extraction on imported consultation
      importBtn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span> Extracting Clinical Entities...`;
      const extractRes = await clinicalRequest(`/api/visits/${visitData.id}/extract`, { method: "POST" });
      if (extractRes.ok) {
        showFeedbackAlert(`Consultation imported & clinical entities extracted! Redirecting to review...`, "success");
        setTimeout(function () {
          window.location.href = `/visit/${visitData.id}/extraction`;
        }, 1200);
      } else {
        showFeedbackAlert(`Consultation transcript draft saved for Visit #${visitData.id}.`, "success");
        setTimeout(function () {
          window.location.href = `/patient/${patientId}/history`;
        }, 1500);
      }

    } catch (err) {
      showFeedbackAlert(err.message, "danger");
    } finally {
      importBtn.disabled = !state.patientConsentGiven;
      importBtn.innerHTML = `<i class="ph-bold ph-download-simple"></i> Save Consultation Transcript Draft`;
    }
  }

  /**
   * Display feedback alert to user
   */
  function showFeedbackAlert(message, type) {
    const alertEl = document.getElementById("submissionFeedbackAlert");
    if (!alertEl) return;

    alertEl.className = `alert alert-${type} shadow-sm d-flex align-items-center gap-2 mb-4`;
    alertEl.innerHTML = `
      <i class="ph-bold ${type === 'success' ? 'ph-check-circle text-success' : type === 'danger' ? 'ph-x-circle text-danger' : 'ph-info text-primary'} fs-5"></i>
      <div>${escapeHtml(message)}</div>
    `;
    alertEl.classList.remove("d-none");
    alertEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // Initialize on DOMContentLoaded
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  return {
    state: state,
    init: init
  };
})();
