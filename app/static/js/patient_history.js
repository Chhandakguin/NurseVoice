/**
 * Patient History & SBAR Clinical Handover Controller.
 * 
 * Implements:
 * 1. Asynchronous care task completion toggling via /api/care-tasks/{id}/toggle.
 * 2. Single-visit SBAR Handover fetching & modal presentation.
 * 3. Longitudinal multi-visit SBAR Handover fetching & modal presentation.
 * 4. Clipboard copying of formatted SBAR clinical summary.
 * 5. Web SpeechSynthesis audio player for shift change verbal handovers.
 * 6. Expandable/collapsible visit record details drawers.
 */

document.addEventListener("DOMContentLoaded", () => {
    const feedback = message => { document.getElementById("historyFeedback").textContent = message; };
    let currentSbarData = null;
    let sbarModal = null;
    const modalEl = document.getElementById("sbarModal");
    if (modalEl && typeof bootstrap !== "undefined") {
        sbarModal = new bootstrap.Modal(modalEl);
    }

    // =========================================================================
    // 1. Care Task Completion Toggle
    // =========================================================================
    document.querySelectorAll(".task-toggle-btn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const taskId = btn.getAttribute("data-task-id");
            if (!taskId) return;

            btn.disabled = true;
            try {
                const res = await clinicalRequest(btn.dataset.endpoint, {
                    method: "PUT",
                    body: JSON.stringify({is_completed: btn.dataset.completed !== "true"}),
                    headers: { "Content-Type": "application/json" }
                });

                if (!res.ok) {
                    const err = await res.json();
                    feedback(`Failed to update task: ${err.detail || "Server error"}`);
                    btn.disabled = false;
                    return;
                }

                const data = await res.json();
                btn.dataset.completed = String(data.is_completed);
                document.getElementById("activeTasks").textContent =
                    document.querySelectorAll('.task-toggle-btn[data-completed="false"]').length + " active";
                const taskCard = document.getElementById(`task-card-${taskId}`);
                const taskDesc = document.getElementById(`task-desc-${taskId}`);

                if (data.is_completed) {
                    btn.classList.remove("nv-btn-outline");
                    btn.classList.add("nv-btn-success");
                    btn.innerHTML = `<i class="ph-bold ph-check-circle"></i> <span>Completed</span>`;
                    if (taskCard) taskCard.classList.add("opacity-75");
                    if (taskDesc) taskDesc.classList.add("text-decoration-line-through");
                } else {
                    btn.classList.remove("nv-btn-success");
                    btn.classList.add("nv-btn-outline");
                    btn.innerHTML = `<i class="ph-bold ph-circle"></i> <span>Mark Complete</span>`;
                    if (taskCard) taskCard.classList.remove("opacity-75");
                    if (taskDesc) taskDesc.classList.remove("text-decoration-line-through");
                }
            } catch (e) {
                feedback("Network error updating care task status.");
            } finally {
                btn.disabled = false;
            }
        });
    });

    // =========================================================================
    // 2. Expand/Collapse Visit Record Drawers
    // =========================================================================
    document.querySelectorAll(".toggle-details-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const targetId = btn.getAttribute("data-target");
            const drawer = document.getElementById(targetId);
            if (!drawer) return;

            if (drawer.classList.contains("d-none")) {
                drawer.classList.remove("d-none");
                btn.innerHTML = `<i class="ph-bold ph-caret-up"></i> <span>Hide Details</span>`;
            } else {
                drawer.classList.add("d-none");
                btn.innerHTML = `<i class="ph-bold ph-caret-down"></i> <span>Record Details</span>`;
            }
        });
    });

    // =========================================================================
    // 3. SBAR Handover Presentation
    // =========================================================================
    function renderSbarToModal(sbar, titleText, subtitleText) {
        currentSbarData = sbar;
        document.getElementById("sbarModalTitle").textContent = titleText;
        document.getElementById("sbarModalSubtitle").textContent = subtitleText;

        // Situation
        document.getElementById("sbarSituationSummary").textContent = sbar.situation.summary;
        const sitList = document.getElementById("sbarSituationPoints");
        sitList.innerHTML = "";
        (sbar.situation.key_points || []).forEach(pt => {
            const li = document.createElement("li");
            li.textContent = pt;
            sitList.appendChild(li);
        });

        // Background
        document.getElementById("sbarBackgroundSummary").textContent = sbar.background.summary;
        const bgList = document.getElementById("sbarBackgroundPoints");
        bgList.innerHTML = "";
        (sbar.background.key_points || []).forEach(pt => {
            const li = document.createElement("li");
            li.textContent = pt;
            bgList.appendChild(li);
        });

        // Assessment
        document.getElementById("sbarAssessmentSummary").textContent = sbar.assessment.summary;
        const assList = document.getElementById("sbarAssessmentPoints");
        assList.innerHTML = "";
        (sbar.assessment.key_points || []).forEach(pt => {
            const li = document.createElement("li");
            li.textContent = pt;
            assList.appendChild(li);
        });

        // Recommendation
        document.getElementById("sbarRecommendationSummary").textContent = sbar.recommendation.summary;
        const recList = document.getElementById("sbarRecommendationPoints");
        recList.innerHTML = "";
        (sbar.recommendation.key_points || []).forEach(pt => {
            const li = document.createElement("li");
            li.textContent = pt;
            recList.appendChild(li);
        });

        // Disclaimer
        document.getElementById("sbarDisclaimerText").textContent = sbar.disclaimer;

        if (sbarModal) {
            sbarModal.show();
        }
    }

    // Single Visit SBAR Handover Trigger
    document.querySelectorAll(".generate-visit-sbar-btn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const visitId = btn.getAttribute("data-visit-id");
            if (!visitId) return;

            btn.disabled = true;
            try {
                const res = await clinicalRequest(`/api/visits/${visitId}/handover`);
                if (!res.ok) {
                    const err = await res.json();
                    feedback(`Cannot load SBAR Handover: ${err.detail || "Error loading handover"}`);
                    btn.disabled = false;
                    return;
                }
                const sbar = await res.json();
                renderSbarToModal(sbar, `Encounter SBAR Handover (Visit #${visitId})`, `Shift transition for ${sbar.patient_name}`);
            } catch (e) {
                feedback("Network error fetching SBAR handover.");
            } finally {
                btn.disabled = false;
            }
        });
    });

    // Longitudinal Patient SBAR Handover Trigger
    document.querySelectorAll(".generate-patient-sbar-btn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const patientId = btn.getAttribute("data-patient-id");
            if (!patientId) return;

            btn.disabled = true;
            try {
                const res = await clinicalRequest(`/api/patients/${patientId}/handover`);
                if (!res.ok) {
                    const err = await res.json();
                    feedback(`Cannot load longitudinal SBAR: ${err.detail || "Error loading handover"}`);
                    btn.disabled = false;
                    return;
                }
                const sbar = await res.json();
                renderSbarToModal(sbar, `Longitudinal Care SBAR Handover`, `Multi-visit care trajectory for ${sbar.patient_name}`);
            } catch (e) {
                feedback("Network error fetching longitudinal SBAR handover.");
            } finally {
                btn.disabled = false;
            }
        });
    });

    // =========================================================================
    // 4. Copy SBAR to Clipboard
    // =========================================================================
    const copyBtn = document.getElementById("copySbarBtn");
    if (copyBtn) {
        copyBtn.addEventListener("click", () => {
            if (!currentSbarData) return;

            let plain = `=== SBAR CLINICAL HANDOVER: ${currentSbarData.patient_name.toUpperCase()} (${currentSbarData.patient_uid}) ===\n`;
            plain += `Generated: ${currentSbarData.generated_at}\n\n`;

            plain += `[S] SITUATION:\n${currentSbarData.situation.summary}\n`;
            (currentSbarData.situation.key_points || []).forEach(pt => plain += `  • ${pt}\n`);

            plain += `\n[B] BACKGROUND:\n${currentSbarData.background.summary}\n`;
            (currentSbarData.background.key_points || []).forEach(pt => plain += `  • ${pt}\n`);

            plain += `\n[A] ASSESSMENT (VERIFIED OBSERVATIONS):\n${currentSbarData.assessment.summary}\n`;
            (currentSbarData.assessment.key_points || []).forEach(pt => plain += `  • ${pt}\n`);

            plain += `\n[R] RECOMMENDATION (DOCUMENTED CARE TASKS):\n${currentSbarData.recommendation.summary}\n`;
            (currentSbarData.recommendation.key_points || []).forEach(pt => plain += `  • ${pt}\n`);

            plain += `\nNOTICE: ${currentSbarData.disclaimer}\n`;

            navigator.clipboard.writeText(plain).then(() => {
                const copyText = document.getElementById("copySbarText");
                if (copyText) copyText.textContent = "Copied!";
                setTimeout(() => {
                    if (copyText) copyText.textContent = "Copy Handover";
                }, 2000);
            }).catch(() => {
                feedback("Failed to copy SBAR handover to clipboard.");
            });
        });
    }

    // =========================================================================
    // 5. Web SpeechSynthesis Audio Narrator for SBAR
    // =========================================================================
    const listenBtn = document.getElementById("listenSbarBtn");
    let isSpeaking = false;

    if (listenBtn) {
        listenBtn.addEventListener("click", () => {
            if (!("speechSynthesis" in window)) {
                feedback("Speech synthesis is not supported in this browser.");
                return;
            }

            if (isSpeaking) {
                window.speechSynthesis.cancel();
                isSpeaking = false;
                document.getElementById("listenSbarText").textContent = "Listen to SBAR";
                return;
            }

            if (!currentSbarData) return;

            const textToSpeak = [currentSbarData.situation, currentSbarData.background,
                currentSbarData.assessment, currentSbarData.recommendation]
                .map(section => [section.title, section.summary, ...section.key_points].join(". ")).join(". ");

            window.speechSynthesis.cancel();
            const utterance = new SpeechSynthesisUtterance(textToSpeak);
            utterance.rate = 0.95;
            utterance.pitch = 1.0;

            utterance.onstart = () => {
                isSpeaking = true;
                document.getElementById("listenSbarText").textContent = "Stop Audio";
            };

            utterance.onend = () => {
                isSpeaking = false;
                document.getElementById("listenSbarText").textContent = "Listen to SBAR";
            };

            utterance.onerror = () => {
                isSpeaking = false;
                document.getElementById("listenSbarText").textContent = "Listen to SBAR";
            };

            window.speechSynthesis.speak(utterance);
        });

        if (modalEl) {
            modalEl.addEventListener("hidden.bs.modal", () => {
                if (window.speechSynthesis) {
                    window.speechSynthesis.cancel();
                    isSpeaking = false;
                    document.getElementById("listenSbarText").textContent = "Listen to SBAR";
                }
            });
        }
    }
});
