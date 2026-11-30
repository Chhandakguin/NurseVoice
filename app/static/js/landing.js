/**
 * NurseVoice — Landing Page Interactive Motion Controller
 * Strictly exclusive to public landing page (landing.html).
 * Implements:
 * 1. Pinned Vanta Topology canvas (disabled on mobile & reduced-motion).
 * 2. Lenis smooth scrolling synchronized with GSAP ScrollTrigger.
 * 3. CSS 3D interactive device perspective with cursor tracking.
 * 4. Spotlight card cursor illumination.
 * 5. Robust offline fallbacks ensuring 100% usability if motion fails.
 */

(function () {
  "use strict";

  // Environmental Capability Detection
  const isTouchOrMobile = window.matchMedia("(max-width: 768px), (pointer: coarse)").matches;
  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Track active instances for safe teardown
  let vantaInstance = null;
  let lenisInstance = null;

  /**
   * 1. Initialize Lenis Smooth Scrolling
   */
  function initLenis() {
    if (isTouchOrMobile || prefersReduced || typeof window.Lenis === "undefined") {
      return;
    }

    try {
      lenisInstance = new window.Lenis({
        duration: 1.1,
        easing: function (t) {
          return Math.min(1, 1.001 - Math.pow(2, -10 * t));
        },
        orientation: "vertical",
        gestureOrientation: "vertical",
        smoothWheel: true,
        wheelMultiplier: 0.9,
        touchMultiplier: 1.2
      });

      // Synchronize with GSAP ScrollTrigger if present
      if (typeof window.ScrollTrigger !== "undefined") {
        lenisInstance.on("scroll", window.ScrollTrigger.update);
      }

      // Drive loop via GSAP ticker for locked frame rates
      if (typeof window.gsap !== "undefined") {
        window.gsap.ticker.add(function (time) {
          lenisInstance.raf(time * 1000);
        });
        window.gsap.ticker.lagSmoothing(0);
      } else {
        function raf(time) {
          lenisInstance.raf(time);
          requestAnimationFrame(raf);
        }
        requestAnimationFrame(raf);
      }
    } catch (err) {
      console.warn("[NurseVoice Landing] Lenis initialization skipped:", err);
    }
  }

  /**
   * 2. Initialize Vanta Topology Hero Mesh
   */
  function initVantaTopology() {
    const el = document.getElementById("heroVantaCanvas");
    if (!el || isTouchOrMobile || prefersReduced) {
      return;
    }

    if (typeof window.VANTA === "undefined" || !window.VANTA.TOPOLOGY || !window.p5) {
      return;
    }

    try {
      vantaInstance = window.VANTA.TOPOLOGY({
        el: el,
        p5: window.p5,
        mouseControls: true,
        touchControls: false,
        gyroControls: false,
        minHeight: 200.00,
        minWidth: 200.00,
        scale: 1.00,
        scaleMobile: 0.75,
        color: 0x9CAF88,          // Approved Sage Green
        backgroundColor: 0xF4F6F2 // Sage Subtle Tint
      });
    } catch (err) {
      console.warn("[NurseVoice Landing] Vanta Topology canvas fallback activated:", err);
      if (el) el.style.display = "none";
    }
  }

  /**
   * 3. Interactive CSS 3D Device Tilt
   */
  function initDevice3DTilt() {
    const stage = document.querySelector(".nv-3d-stage");
    const device = document.querySelector(".nv-3d-device");

    if (!stage || !device || isTouchOrMobile || prefersReduced) {
      return;
    }

    let rafId = null;
    let targetRotateX = 0;
    let targetRotateY = 0;
    let currentRotateX = 0;
    let currentRotateY = 0;

    function onMouseMove(e) {
      const rect = stage.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;

      // Normalize from -1 to 1 relative to center
      const normX = (x / rect.width) * 2 - 1;
      const normY = (y / rect.height) * 2 - 1;

      // Subtle, controlled tilt angles (max 7-9 deg)
      targetRotateX = -normY * 8;
      targetRotateY = normX * 10;

      if (!rafId) {
        rafId = requestAnimationFrame(updateTransform);
      }
    }

    function updateTransform() {
      // Smooth lerp damping
      currentRotateX += (targetRotateX - currentRotateX) * 0.08;
      currentRotateY += (targetRotateY - currentRotateY) * 0.08;

      device.style.transform = `rotateX(${currentRotateX.toFixed(2)}deg) rotateY(${currentRotateY.toFixed(2)}deg)`;

      if (Math.abs(targetRotateX - currentRotateX) > 0.02 || Math.abs(targetRotateY - currentRotateY) > 0.02) {
        rafId = requestAnimationFrame(updateTransform);
      } else {
        rafId = null;
      }
    }

    function onMouseLeave() {
      targetRotateX = 0;
      targetRotateY = 0;
      if (!rafId) {
        rafId = requestAnimationFrame(updateTransform);
      }
    }

    stage.addEventListener("mousemove", onMouseMove);
    stage.addEventListener("mouseleave", onMouseLeave);
  }

  /**
   * 4. Spotlight Card Hover Illumination
   */
  function initSpotlightCards() {
    if (isTouchOrMobile || prefersReduced) {
      return;
    }

    const cards = document.querySelectorAll(".nv-spotlight-card");
    cards.forEach(function (card) {
      card.addEventListener("mousemove", function (e) {
        const rect = card.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        card.style.setProperty("--mouse-x", `${x}px`);
        card.style.setProperty("--mouse-y", `${y}px`);
      });
    });
  }

  /**
   * 5. GSAP Entrance Choreography
   */
  function initEntranceAnimations() {
    if (prefersReduced || typeof window.gsap === "undefined") {
      return;
    }

    try {
      const tl = window.gsap.timeline({ defaults: { ease: "power2.out" } });

      tl.from(".nv-hero-badge", { opacity: 0, y: -15, duration: 0.5 })
        .from(".nv-hero-title", { opacity: 0, y: 25, duration: 0.65 }, "-=0.3")
        .from(".nv-hero-subtitle", { opacity: 0, y: 15, duration: 0.5 }, "-=0.35")
        .from(".nv-hero-actions", { opacity: 0, y: 15, duration: 0.45 }, "-=0.3")
        .from(".nv-3d-stage", { opacity: 0, scale: 0.95, duration: 0.75 }, "-=0.4");

      // ScrollTrigger batch reveals on workflow cards if present
      if (typeof window.ScrollTrigger !== "undefined") {
        window.ScrollTrigger.batch(".nv-step-card", {
          onEnter: function (elements) {
            window.gsap.from(elements, {
              opacity: 0,
              y: 20,
              stagger: 0.12,
              duration: 0.55,
              ease: "power2.out"
            });
          },
          once: true
        });
      }
    } catch (err) {
      console.warn("[NurseVoice Landing] GSAP animation skipped:", err);
    }
  }

  /**
   * Main Initialization Handler
   */
  function init() {
    initVantaTopology();
    initLenis();
    initDevice3DTilt();
    initSpotlightCards();
    initEntranceAnimations();

    // Clean teardown on page navigation
    window.addEventListener("beforeunload", function () {
      if (vantaInstance && typeof vantaInstance.destroy === "function") {
        vantaInstance.destroy();
      }
      if (lenisInstance && typeof lenisInstance.destroy === "function") {
        lenisInstance.destroy();
      }
    });
  }

  // Trigger on DOMContentLoaded
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
