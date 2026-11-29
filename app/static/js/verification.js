/**
 * Clinical Verification & Conversational Corrections Controller.
 * 
 * Implements:
 * 1. Web SpeechRecognition for conversational voice corrections with language selection (en-IN, hi-IN, bn-IN).
 * 2. Web SpeechSynthesis for speaking out alerts and audio confirmations.
 * 3. Two-phase correction flow: Preview proposed diff -> Nurse confirmation with expected_revision.
 * 4. Item-level and Bulk verification with persistent status.
 * 5. Revision-aware finalization and correct patient history redirection.
 * 6. Explicit 'Not Measured' clarification handling.
 */

document.addEventListener("DOMContentLoaded", () => {
    const visitId = window.CURRENT_VISIT_ID;
    const patientId = window.CURRENT_PATIENT_ID;
    let currentRevision = window.CURRENT_REVISION;
    let pendingCorrectionCmd = null;

    // Elements
    const verifyAllBtn = document.getElementById("verifyAllBtn");
    const finalizeVisitBtn = document.getElementById("finalizeVisitBtn");
    const startVoiceBtn = document.getElementById("startCorrectionVoiceBtn");
    const langSelect = document.getElementById("correctionSpeechLang");
    const correctionInput = document.getElementById("correctionTextInput");
    const previewBtn = document.getElementById("previewCorrectionBtn");
    const previewBox = document.getElementById("correctionPreviewBox");
    const previewExplanation = document.getElementById("previewExplanationText");
    const applyCorrectionBtn = document.getElementById("applyCorrectionBtn");
    const cancelCorrectionBtn = document.getElementById("cancelCorrectionBtn");
    const ttsReadBtn = document.getElementById("ttsReadAlertsBtn");

    // =========================================================================
    // 1. Web SpeechSynthesis (Text-to-Speech Feedback)
    // =========================================================================
    function speakText(text) {
        if (!("speechSynthesis" in window)) {
            console.warn("SpeechSynthesis not supported in this browser.");
            return;
        }
        window.speechSynthesis.cancel(); // Stop any ongoing speech
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.rate = 1.0;
        utterance.pitch = 1.0;
        window.speechSynthesis.speak(utterance);
    }

    if (ttsReadBtn) {
        ttsReadBtn.addEventListener("click", () => {
            const alertRows = document.querySelectorAll("#ambiguitiesList .body-5");
            if (alertRows.length === 0) {
                speakText("No unresolved clinical alerts for this record.");
                return;
            }
            let speech = `Attention visiting nurse: There are ${alertRows.length} clinical review alerts. `;
            alertRows.forEach((row, i) => {
                speech += `Alert ${i + 1}: ${row.textContent}. `;
            });
            speakText(speech);
        });
    }

    // =========================================================================
    // 2. Web SpeechRecognition (Conversational Dictation for Corrections)
    // =========================================================================
    let recognition = null;
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (SpeechRec && startVoiceBtn) {
        recognition = new SpeechRec();
        recognition.continuous = false;
        recognition.interimResults = false;
        recognition.lang = langSelect ? langSelect.value : "en-IN";

        if (langSelect) {
            langSelect.addEventListener("change", () => {
                if (recognition) recognition.lang = langSelect.value;
            });
        }

        recognition.onstart = () => {
            startVoiceBtn.classList.remove("btn-outline-secondary");
            startVoiceBtn.classList.add("btn-danger");
            document.getElementById("micText").textContent = "Listening...";
        };

        recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript;
            if (correctionInput) {
                correctionInput.value = transcript;
                triggerCorrectionPreview(transcript);
            }
        };

        recognition.onerror = (e) => {
            console.error("Speech recognition error:", e);
            resetVoiceBtn();
        };

        recognition.onend = () => {
            resetVoiceBtn();
        };

        startVoiceBtn.addEventListener("click", () => {
            try {
                if (langSelect) recognition.lang = langSelect.value;
                recognition.start();
            } catch (e) {
                recognition.stop();
                resetVoiceBtn();
            }
        });
    }

    function resetVoiceBtn() {
        if (!startVoiceBtn) return;
        startVoiceBtn.classList.remove("btn-danger");
        startVoiceBtn.classList.add("btn-outline-secondary");
        document.getElementById("micText").textContent = "Speak Correction";
    }

    // Enter key support on text input
    if (correctionInput) {
        correctionInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                e.preventDefault();
                triggerCorrectionPreview(correctionInput.value);
            }
        });
    }

    // =========================================================================
    // 3. Correction Preview & Apply (Two-Phase Flow)
    // =========================================================================
    async function triggerCorrectionPreview(text) {
        if (!text || !text.trim()) return;

        try {
            const res = await fetch(`/api/visits/${visitId}/correct/preview`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ command_text: text.trim() })
            });

            if (!res.ok) {
                const err = await res.json();
                alert(`Correction error: ${err.detail || "Unsupported command"}`);
                return;
            }

            const data = await res.json();
            pendingCorrectionCmd = text.trim();
            previewExplanation.textContent = data.explanation;
            previewBox.classList.remove("d-none");
            speakText(`Proposed change: ${data.explanation}`);
        } catch (e) {
            alert("Error previewing correction. Please check connection.");
        }
    }

    if (previewBtn) {
        previewBtn.addEventListener("click", () => {
            const txt = correctionInput ? correctionInput.value : "";
            triggerCorrectionPreview(txt);
        });
    }

    if (cancelCorrectionBtn) {
        cancelCorrectionBtn.addEventListener("click", () => {
            previewBox.classList.add("d-none");
            pendingCorrectionCmd = null;
            if (correctionInput) correctionInput.value = "";
        });
    }

    if (applyCorrectionBtn) {
        applyCorrectionBtn.addEventListener("click", async () => {
            if (!pendingCorrectionCmd) return;

            try {
                const res = await fetch(`/api/visits/${visitId}/correct/apply`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        expected_revision: currentRevision,
                        command_text: pendingCorrectionCmd,
                        preview_confirmed: true
                    })
                });

                if (res.status === 409) {
                    alert("Record was modified concurrently. Page will refresh to latest revision.");
                    window.location.reload();
                    return;
                }

                if (!res.ok) {
                    const err = await res.json();
                    alert(`Failed to apply correction: ${err.detail}`);
                    return;
                }

                const result = await res.json();
                currentRevision = result.new_revision;
                window.CURRENT_REVISION = result.new_revision;
                speakText("Correction applied. Prior verifications have been reset.");

                // Direct reload with revision query to bypass any browser cache
                window.location.href = window.location.pathname + "?rev=" + result.new_revision + "&t=" + new Date().getTime();
            } catch (e) {
                alert("Network error applying correction.");
            }
        });
    }

    // =========================================================================
    // 4. Item Verification & Acknowledging Extremes
    // =========================================================================
    document.querySelectorAll(".verify-item-btn").forEach(btn => {
        btn.addEventListener("click", async (e) => {
            const cat = btn.getAttribute("data-cat");
            const key = btn.getAttribute("data-key");

            try {
                const res = await fetch(`/api/visits/${visitId}/verify-item`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        expected_revision: currentRevision,
                        item_category: cat,
                        item_key: key,
                        acknowledge_extreme: false
                    })
                });

                if (res.status === 409) {
                    alert("Revision conflict: Record was updated elsewhere. Reloading.");
                    window.location.reload();
                    return;
                }

                if (res.ok) {
                    const resData = await res.json();
                    btn.classList.remove("nv-btn-outline");
                    btn.classList.add("nv-btn-teal");
                    btn.innerHTML = `<i class="ph-bold ph-check-circle"></i> <span>Verified</span>`;
                    btn.disabled = true;

                    // If all confirmed
                    if (resData.confirmed_by_nurse && resData.verification_status === "verified") {
                        const statusBadge = document.getElementById("verificationStatusBadge");
                        const statusText = document.getElementById("verificationStatusText");
                        if (statusBadge) {
                            statusBadge.classList.remove("nv-badge-warning");
                            statusBadge.classList.add("nv-badge-success");
                        }
                        if (statusText) statusText.textContent = "Verified";
                        if (finalizeVisitBtn) finalizeVisitBtn.disabled = false;
                        speakText("All observations verified. You may now finalize the record.");
                    }
                }
            } catch (e) {
                alert("Error verifying item.");
            }
        });
    });

    document.querySelectorAll(".ack-btn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const field = btn.getAttribute("data-field");
            try {
                const res = await fetch(`/api/visits/${visitId}/verify-item`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        expected_revision: currentRevision,
                        item_category: "ambiguity",
                        item_key: field,
                        acknowledge_extreme: true
                    })
                });

                if (res.status === 400) {
                    const err = await res.json();
                    alert(`Cannot acknowledge: ${err.detail}`);
                    return;
                }

                if (res.ok) {
                    btn.classList.remove("nv-btn-outline");
                    btn.classList.add("nv-btn-teal");
                    btn.innerHTML = `<i class="ph-bold ph-check"></i> <span>Acknowledged</span>`;
                    btn.disabled = true;
                }
            } catch (e) {
                alert("Error acknowledging reading.");
            }
        });
    });

    // Clarify / Resolve Ambiguities Trigger
    document.querySelectorAll(".clarify-trigger-btn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const field = btn.getAttribute("data-field");
            const reason = btn.getAttribute("data-reason");

            let promptMsg = `Provide clarification for ${field} (${reason}):\n`;
            if (field.includes("glucose") || reason.toLowerCase().includes("glucose")) {
                promptMsg += `Enter context (Fasting / Postprandial / Random) or unit (mg/dL / mmol/L):`;
            } else if (field.includes("temperature") || reason.toLowerCase().includes("temperature")) {
                promptMsg += `Enter unit (°F / °C) or corrected temperature:`;
            } else {
                promptMsg += `Enter corrected value or clarification:`;
            }

            const nurseInput = prompt(promptMsg);
            if (nurseInput === null || !nurseInput.trim()) return;

            const trimmed = nurseInput.trim();
            const payload = {
                expected_revision: currentRevision,
                field: field
            };

            if (["fasting", "postprandial", "random"].includes(trimmed.toLowerCase())) {
                payload.glucose_context = trimmed.charAt(0).toUpperCase() + trimmed.slice(1).toLowerCase();
            } else if (["°f", "fahrenheit", "f"].includes(trimmed.toLowerCase())) {
                payload.temperature_unit = "°F";
            } else if (["°c", "celsius", "c"].includes(trimmed.toLowerCase())) {
                payload.temperature_unit = "°C";
            } else if (["mg/dl", "mgdl"].includes(trimmed.toLowerCase())) {
                payload.glucose_unit = "mg/dL";
            } else if (["mmol/l", "mmoll"].includes(trimmed.toLowerCase())) {
                payload.glucose_unit = "mmol/L";
            } else if (!isNaN(parseFloat(trimmed))) {
                payload.clarified_value = parseFloat(trimmed);
            } else {
                payload.clinical_rationale = trimmed;
            }

            try {
                const res = await fetch(`/api/visits/${visitId}/clarify`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload)
                });

                if (res.status === 409) {
                    alert("Revision conflict: Reloading.");
                    window.location.reload();
                    return;
                }

                if (!res.ok) {
                    const err = await res.json();
                    alert(`Clarification error: ${err.detail}`);
                    return;
                }

                const result = await res.json();
                currentRevision = result.new_revision;
                window.CURRENT_REVISION = result.new_revision;
                speakText(`${field} clarification applied. Verifications reset.`);
                window.location.href = window.location.pathname + "?rev=" + result.new_revision;
            } catch (e) {
                alert("Network error submitting clarification.");
            }
        });
    });

    // Mark Care Task as Completed
    document.querySelectorAll(".complete-task-btn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const taskId = btn.getAttribute("data-key");
            try {
                const res = await fetch(`/api/visits/${visitId}/care-tasks/${taskId}/complete`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" }
                });

                if (res.ok) {
                    btn.classList.remove("nv-btn-outline");
                    btn.classList.add("nv-btn-success");
                    btn.innerHTML = `<i class="ph-bold ph-check-circle"></i> <span>Completed</span>`;
                    btn.disabled = true;
                } else {
                    const err = await res.json();
                    alert(`Failed to complete task: ${err.detail}`);
                }
            } catch (e) {
                alert("Network error completing care task.");
            }
        });
    });

    // Clarification for Not Measured
    document.querySelectorAll(".not-measured-btn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const field = btn.getAttribute("data-field");
            const rationale = prompt(`Please provide clinical rationale for not measuring ${field}:`, "Clinically stable; patient requested deferral");
            if (rationale === null) return;

            try {
                const res = await fetch(`/api/visits/${visitId}/clarify`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        expected_revision: currentRevision,
                        field: field,
                        not_measured: true,
                        clinical_rationale: rationale.trim() || "Clinician judgment"
                    })
                });

                if (res.status === 409) {
                    alert("Revision conflict: Reloading.");
                    window.location.reload();
                    return;
                }

                if (!res.ok) {
                    const err = await res.json();
                    alert(`Clarification error: ${err.detail}`);
                    return;
                }

                const result = await res.json();
                currentRevision = result.new_revision;
                window.CURRENT_REVISION = result.new_revision;
                speakText(`${field} marked as not measured.`);
                window.location.href = window.location.pathname + "?rev=" + result.new_revision;
            } catch (e) {
                alert("Network error marking field not measured.");
            }
        });
    });

    // =========================================================================
    // 5. Bulk Verification
    // =========================================================================
    if (verifyAllBtn) {
        verifyAllBtn.addEventListener("click", async () => {
            try {
                const res = await fetch(`/api/visits/${visitId}/verify-all`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        expected_revision: currentRevision,
                        nurse_signature: "Visiting Nurse Verified"
                    })
                });

                if (res.status === 400) {
                    const err = await res.json();
                    alert(`Verification blocked: ${err.detail}`);
                    return;
                }

                if (res.status === 409) {
                    alert("Revision conflict: Page will reload.");
                    window.location.reload();
                    return;
                }

                if (res.ok) {
                    speakText("All observations verified. You may now finalize the record.");
                    window.location.reload();
                }
            } catch (e) {
                alert("Network error during bulk verification.");
            }
        });
    }

    // =========================================================================
    // 6. Finalization Gateway
    // =========================================================================
    if (finalizeVisitBtn) {
        finalizeVisitBtn.addEventListener("click", async () => {
            if (!confirm("Are you sure you want to permanently finalize this clinical record? Finalized records cannot be modified.")) {
                return;
            }

            try {
                const res = await fetch(`/api/visits/${visitId}/finalize`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        expected_revision: currentRevision,
                        nurse_notes: "Completed home documentation."
                    })
                });

                if (res.status === 400) {
                    const err = await res.json();
                    alert(`Cannot finalize: ${err.detail}`);
                    return;
                }

                if (res.status === 409) {
                    alert("Revision conflict: Stale record. Page will reload.");
                    window.location.reload();
                    return;
                }

                if (res.ok) {
                    alert("Clinical visit documentation successfully finalized and permanently locked.");
                    const targetPatientId = patientId || window.CURRENT_PATIENT_ID;
                    if (targetPatientId) {
                        window.location.href = `/patient/${targetPatientId}/history`;
                    } else {
                        window.location.href = `/`;
                    }
                }
            } catch (e) {
                alert("Network error during finalization.");
            }
        });
    }
});