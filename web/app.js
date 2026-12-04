// Sutradhara-Bot Interactive Simulation Lab (Pure Client-Side + Three.js STL)

(function () {
  "use strict";

  const DATA = window.SUTRADHARA_SIM_DATA;
  if (!DATA) {
    console.error("Missing window.SUTRADHARA_SIM_DATA");
    return;
  }

  // -------------------------------------------------------------------------
  // Utility: HiDPI Canvas setup
  // -------------------------------------------------------------------------
  function fitCanvas(canvas, cssW, cssH) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = cssW || canvas.clientWidth || canvas.width;
    const h = cssH || Math.round(w * (canvas.height / canvas.width));
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  // Sample exact exported kicker cycle array cleanly at any theta in [0, 360)
  function sampleCycle(thetaDeg) {
    const t = ((thetaDeg % 360) + 360) % 360;
    const arr = DATA.cycle.theta;
    let lo = 0;
    let hi = arr.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid] < t) lo = mid + 1;
      else hi = mid;
    }
    const i1 = lo;
    const i0 = Math.max(0, i1 - 1);
    const span = Math.max(1e-6, arr[i1] - arr[i0]);
    const a = i1 === i0 ? 0 : Math.max(0, Math.min(1, (t - arr[i0]) / span));
    const lerp = (k) => DATA.cycle[k][i0] * (1 - a) + DATA.cycle[k][i1] * a;
    return {
      theta: t,
      s: lerp("s"),
      psi: lerp("psi"),
      rCam: lerp("rCam"),
      torque: lerp("torque"),
      pressure: lerp("pressure"),
      trans: lerp("trans"),
      yB: lerp("yB"),
      F: [
        DATA.cycle.F[i0][0] * (1 - a) + DATA.cycle.F[i1][0] * a,
        DATA.cycle.F[i0][1] * (1 - a) + DATA.cycle.F[i1][1] * a,
      ],
      A: [
        DATA.cycle.A[i0][0] * (1 - a) + DATA.cycle.A[i1][0] * a,
        DATA.cycle.A[i0][1] * (1 - a) + DATA.cycle.A[i1][1] * a,
      ],
    };
  }

  // -------------------------------------------------------------------------
  // 1. KICKER YANTRA DIGITAL TWIN
  // -------------------------------------------------------------------------
  function initKickerSim() {
    const mechCanvas = document.getElementById("kicker-mech-canvas");
    const plotCanvas = document.getElementById("kicker-plot-canvas");
    const sliderTheta = document.getElementById("kicker-theta-slider");
    const valTheta = document.getElementById("kicker-theta-val");
    const btnPlay = document.getElementById("kicker-play-btn");
    const btnFire = document.getElementById("kicker-fire-btn");
    const selMotor = document.getElementById("kicker-motor-select");

    const rdPhase = document.getElementById("rd-kick-phase");
    const rdTorque = document.getElementById("rd-kick-torque");
    const rdMargin = document.getElementById("rd-kick-margin");
    const rdStroke = document.getElementById("rd-kick-stroke");
    const rdAngles = document.getElementById("rd-kick-angles");
    const rdSpeed = document.getElementById("rd-kick-speed");

    // Populate motor selector
    const P = DATA.params;
    Object.entries(P.MOTOR_VARIANTS).forEach(([name, stall]) => {
      const opt = document.createElement("option");
      opt.value = stall;
      opt.textContent = `${name} (${stall.toFixed(1)} N·mm)`;
      selMotor.appendChild(opt);
    });

    let theta = 305.0; // start armed dwell
    let playing = false;
    let firingSequence = null; // null or { stage, ballY, ballVy, timer }
    let ballY = 79.0 + 21.0; // resting against front pocket (radius 21 mm centered at Y=100, back at 79)
    let ballVy = 0.0;

    function getPhaseLabel(th) {
      if (th < P.THETA_RAMP) return { text: "SOFT TORQUE RAMP", cls: "pill warn" };
      if (th < P.THETA_ARMED_START) return { text: "CONSTANT TORQUE CHARGE", cls: "pill ok" };
      if (th < P.THETA_RELEASE) return { text: "KW11 ARMED DWELL (0 mA)", cls: "pill ok" };
      return { text: "STEP RELEASE & SNAP", cls: "pill alert" };
    }

    function updateReadout(st) {
      const stall = parseFloat(selMotor.value) || 127.5;
      const peakMargin = stall / P.T_PEAK_NMM;
      const ph = getPhaseLabel(st.theta);
      rdPhase.textContent = ph.text;
      rdPhase.className = ph.cls;

      valTheta.textContent = `${st.theta.toFixed(1)}°`;
      sliderTheta.value = st.theta;
      rdTorque.textContent = `${st.torque.toFixed(1)} N·mm`;
      rdMargin.textContent = `${peakMargin.toFixed(2)}× (min ≥ 2.0×)`;
      rdStroke.textContent = `${st.s.toFixed(2)} / ${P.SPRING_TRAVEL.toFixed(1)} mm`;
      rdAngles.textContent = `φ ${st.pressure.toFixed(1)}° | μ ${st.trans.toFixed(1)}°`;
      rdSpeed.textContent = firingSequence ? `${(ballVy / 1000).toFixed(2)} m/s` : `${P.V_BALL_MPS.toFixed(2)} m/s est.`;
    }

    function drawMechanism(st) {
      const { ctx, w, h } = fitCanvas(mechCanvas, mechCanvas.clientWidth || 720, 360);
      ctx.clearRect(0, 0, w, h);

      // World Y in [-34, 145], Z in [0, 68]
      const yMin = -32;
      const yMax = 148;
      const zMin = 0;
      const zMax = 68;
      const pad = 24;
      const scale = Math.min((w - 2 * pad) / (yMax - yMin), (h - 2 * pad) / (zMax - zMin));
      const ox = pad - yMin * scale;
      const oy = h - pad + zMin * scale;

      const toPx = (y, z) => [ox + y * scale, oy - z * scale];

      // Background grid
      ctx.strokeStyle = "rgba(148,163,184,0.08)";
      ctx.lineWidth = 1;
      for (let yg = -30; yg <= 140; yg += 10) {
        const [px] = toPx(yg, 0);
        ctx.beginPath();
        ctx.moveTo(px, 0);
        ctx.lineTo(px, h);
        ctx.stroke();
      }
      for (let zg = 0; zg <= 65; zg += 10) {
        const [, py] = toPx(0, zg);
        ctx.beginPath();
        ctx.moveTo(0, py);
        ctx.lineTo(w, py);
        ctx.stroke();
      }

      // Floor line Z=0
      const [flx1, fly1] = toPx(yMin, 0);
      const [flx2, fly2] = toPx(yMax, 0);
      ctx.strokeStyle = "#10b981";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(flx1, fly1);
      ctx.lineTo(flx2, fly2);
      ctx.stroke();

      // Base Plate Z in [15, 18], Battery Bay bottom Z=55, Rear Drive Motor Y in [-25,-20]
      ctx.fillStyle = "#1e293b";
      const [bpX, bpY] = toPx(-28, 18);
      ctx.fillRect(bpX, bpY, 108 * scale, 3 * scale);
      ctx.fillStyle = "rgba(56,189,248,0.12)";
      ctx.strokeStyle = "rgba(56,189,248,0.4)";
      ctx.lineWidth = 1.2;
      const [batX, batY] = toPx(-28, 63);
      ctx.fillRect(batX, batY, 92 * scale, 8 * scale);
      ctx.strokeRect(batX, batY, 92 * scale, 8 * scale);

      ctx.fillStyle = "#94a3b8";
      ctx.font = "11px JetBrains Mono, monospace";
      ctx.fillText("2S LiPo Floor (Z = 55 mm)", batX + 6, batY + 8 * scale - 4);
      ctx.fillText("Base Plate (Z = 18 mm)", bpX + 6, bpY + 14);

      // Rear M2 N20 Motor end clearance marker Y=-20
      const [rmX, rmY] = toPx(-29, 29);
      ctx.fillStyle = "rgba(100,116,139,0.45)";
      ctx.fillRect(rmX, rmY, 9 * scale, 10 * scale);
      ctx.fillStyle = "#64748b";
      ctx.fillText("M2 tail (-20)", rmX - 2, rmY - 4);

      // Front Pocket Chord Y=79 vertical guide
      const [pkX, pkY1] = toPx(79, 2);
      const [, pkY2] = toPx(79, 44);
      ctx.strokeStyle = "rgba(16,185,129,0.65)";
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(pkX, pkY1);
      ctx.lineTo(pkX, pkY2);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#6ee7b7";
      ctx.fillText("Front Chord Y=79", pkX - 38, pkY2 - 5);

      // Rotating Snail Cam at O_C
      const [ocX, ocY] = toPx(P.O_C[0], P.O_C[1]);
      const thRad = (st.theta * Math.PI) / 180;
      const cT = Math.cos(thRad);
      const sT = Math.sin(thRad);
      ctx.beginPath();
      DATA.camContourLocal.forEach(([ly, lz], idx) => {
        const wy = P.O_C[0] + ly * cT - lz * sT;
        const wz = P.O_C[1] + ly * sT + lz * cT;
        const [px, py] = toPx(wy, wz);
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.closePath();
      ctx.fillStyle = "rgba(245, 158, 11, 0.25)";
      ctx.fill();
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 2.2;
      ctx.stroke();

      // Cam hub shaft
      ctx.beginPath();
      ctx.arc(ocX, ocY, 3 * scale, 0, Math.PI * 2);
      ctx.fillStyle = "#f59e0b";
      ctx.fill();

      // Spring Coils from wall Y=18 to Striker back Y=st.yB - 14
      const springStartY = 26;
      const springEndY = st.yB - 10;
      const [spX1, spY] = toPx(springStartY, P.Z_STRIKER);
      const [spX2] = toPx(springEndY, P.Z_STRIKER);
      const coils = 9;
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(spX1, spY);
      for (let k = 0; k < coils; k++) {
        const t1 = spX1 + ((k + 0.25) / coils) * (spX2 - spX1);
        const t2 = spX1 + ((k + 0.75) / coils) * (spX2 - spX1);
        ctx.lineTo(t1, spY - 5 * scale * 0.65);
        ctx.lineTo(t2, spY + 5 * scale * 0.65);
      }
      ctx.lineTo(spX2, spY);
      ctx.stroke();

      // Striker head (Y from springEndY to st.yB)
      const [stX, stTopY] = toPx(springEndY, P.Z_STRIKER + 6);
      const [stFaceX] = toPx(st.yB, P.Z_STRIKER);
      ctx.fillStyle = "#cbd5e1";
      ctx.fillRect(stX, stTopY, stFaceX - stX, 12 * scale);
      ctx.fillStyle = "#0ea5e9";
      ctx.fillRect(stFaceX - 2.5 * scale, stTopY, 2.5 * scale, 12 * scale);

      // Coupler Link A -> B
      const [ax, ay] = toPx(st.A[0], st.A[1]);
      const [bx, by] = toPx(st.yB - 5, P.Z_STRIKER);
      ctx.strokeStyle = "#10b981";
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
      ctx.stroke();

      // Rocker Arm (O_R -> F and O_R -> A)
      const [orX, orY] = toPx(P.O_R[0], P.O_R[1]);
      const [fx, fy] = toPx(st.F[0], st.F[1]);
      ctx.strokeStyle = "#e2e8f0";
      ctx.lineWidth = 5;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(fx, fy);
      ctx.lineTo(orX, orY);
      ctx.lineTo(ax, ay);
      ctx.stroke();
      ctx.lineCap = "butt";

      // Follower Roller F
      ctx.beginPath();
      ctx.arc(fx, fy, P.R_FOLLOWER * scale, 0, Math.PI * 2);
      ctx.fillStyle = "#38bdf8";
      ctx.fill();

      // Pivot Pins O_R, A, B
      [[orX, orY, "#f8fafc"], [ax, ay, "#10b981"], [bx, by, "#10b981"]].forEach(([px, py, col]) => {
        ctx.beginPath();
        ctx.arc(px, py, 2.1 * scale, 0, Math.PI * 2);
        ctx.fillStyle = col;
        ctx.fill();
      });

      // Golf Ball (42 mm diameter, center Z=21 mm)
      const [ballPxX, ballPxY] = toPx(ballY, 21.0);
      const ballGrad = ctx.createRadialGradient(
        ballPxX - 5, ballPxY - 6, 3,
        ballPxX, ballPxY, 21.0 * scale
      );
      ballGrad.addColorStop(0, "#fed7aa");
      ballGrad.addColorStop(0.35, "#f97316");
      ballGrad.addColorStop(1, "#9a3412");
      ctx.beginPath();
      ctx.arc(ballPxX, ballPxY, 21.0 * scale, 0, Math.PI * 2);
      ctx.fillStyle = ballGrad;
      ctx.fill();
      ctx.strokeStyle = "#fb923c";
      ctx.lineWidth = 1.5;
      ctx.stroke();

      // Annotations
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "11px Inter, sans-serif";
      ctx.fillText(`Cam θ = ${st.theta.toFixed(0)}°`, ocX - 24, ocY + 23 * scale);
      ctx.fillText("O_R", orX + 7, orY - 6);
      ctx.fillText(`Ball Ø42 mm`, ballPxX - 28, ballPxY - 24 * scale);
    }

    function drawPlot(st) {
      const { ctx, w, h } = fitCanvas(plotCanvas, plotCanvas.clientWidth || 500, 215);
      ctx.clearRect(0, 0, w, h);

      const padL = 42, padR = 42, padT = 18, padB = 28;
      const pw = w - padL - padR;
      const ph = h - padT - padB;
      const xOf = (th) => padL + (th / 360) * pw;
      const yTorq = (tq) => padT + ph - (Math.min(140, Math.max(0, tq)) / 140) * ph;
      const yLift = (s) => padT + ph - (s / 13.0) * ph;

      // Grid
      ctx.strokeStyle = "rgba(148,163,184,0.1)";
      ctx.lineWidth = 1;
      [0, 35, 70, 105, 140].forEach((tVal) => {
        const y = yTorq(tVal);
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(w - padR, y);
        ctx.stroke();
        ctx.fillStyle = "#64748b";
        ctx.font = "10px JetBrains Mono, monospace";
        ctx.fillText(String(tVal), 8, y + 3);
      });

      // Armed dwell shaded band [295, 315]
      ctx.fillStyle = "rgba(16,185,129,0.12)";
      ctx.fillRect(xOf(295), padT, xOf(315) - xOf(295), ph);

      // Selected motor 50% limit dashed line
      const stall = parseFloat(selMotor.value) || 127.5;
      const halfStall = stall * 0.5;
      const yLim = yTorq(halfStall);
      if (yLim >= padT && yLim <= padT + ph) {
        ctx.strokeStyle = "rgba(244,63,94,0.7)";
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(padL, yLim);
        ctx.lineTo(w - padR, yLim);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = "#fda4af";
        ctx.font = "10px Inter, sans-serif";
        ctx.fillText(`50% Motor Limit (${halfStall.toFixed(0)} N·mm)`, padL + 6, Math.max(padT + 10, yLim - 4));
      }

      // Torque curve
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      DATA.cycle.theta.forEach((th, i) => {
        const px = xOf(th);
        const py = yTorq(DATA.cycle.torque[i]);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();

      // Striker lift curve s(theta)
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2;
      ctx.beginPath();
      DATA.cycle.theta.forEach((th, i) => {
        const px = xOf(th);
        const py = yLift(DATA.cycle.s[i]);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();

      // Playhead cursor
      const cx = xOf(st.theta);
      ctx.strokeStyle = "#f8fafc";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(cx, padT);
      ctx.lineTo(cx, padT + ph);
      ctx.stroke();

      // Axis labels
      ctx.fillStyle = "#94a3b8";
      ctx.font = "10px Inter, sans-serif";
      ctx.fillText("Torque (N·mm) — Amber", padL, h - 8);
      ctx.fillStyle = "#38bdf8";
      ctx.fillText("Striker s (mm) — Cyan", w - padR - 125, h - 8);
    }

    function renderKicker() {
      const st = sampleCycle(theta);
      drawMechanism(st);
      drawPlot(st);
      updateReadout(st);
    }

    sliderTheta.addEventListener("input", () => {
      playing = false;
      firingSequence = null;
      ballY = 100.0;
      ballVy = 0.0;
      btnPlay.textContent = "Play Continuous";
      theta = parseFloat(sliderTheta.value);
      renderKicker();
    });

    selMotor.addEventListener("change", renderKicker);

    btnPlay.addEventListener("click", () => {
      playing = !playing;
      firingSequence = null;
      ballY = 100.0;
      ballVy = 0.0;
      btnPlay.textContent = playing ? "Pause Cycle" : "Play Continuous";
    });

    btnFire.addEventListener("click", () => {
      playing = false;
      btnPlay.textContent = "Play Continuous";
      theta = 305.0;
      ballY = 88.0; // rolled into 13 mm pocket
      ballVy = 0.0;
      firingSequence = { timer: 0.0, launched: false };
    });

    let lastTs = performance.now();
    function tickKicker(ts) {
      const dt = Math.min(0.05, (ts - lastTs) / 1000);
      lastTs = ts;

      if (firingSequence) {
        firingSequence.timer += dt;
        if (firingSequence.timer < 0.25) {
          // Wait briefly on pocket break-beam detection, then advance cam past 315
          theta = 305.0 + (firingSequence.timer / 0.25) * 10.5;
        } else {
          if (!firingSequence.launched) {
            firingSequence.launched = true;
            ballVy = P.V_BALL_MPS * 1000.0 * 0.14; // visual timescale ~0.14x so human eye sees ball impulse cleanly
          }
          theta = (theta + 220 * dt) % 360;
          ballY += ballVy * dt;
          ballVy *= 0.992;
          // Auto-rearm until back in armed dwell [303..308]
          if (theta >= 303 && theta <= 308 && firingSequence.timer > 0.85) {
            theta = 305.0;
            firingSequence = null;
            ballY = 100.0;
            ballVy = 0.0;
          }
        }
        renderKicker();
      } else if (playing) {
        const prev = theta;
        theta = (theta + 110 * dt) % 360;
        if (prev < 315 && theta >= 315) {
          ballY = 88.0;
          ballVy = P.V_BALL_MPS * 1000.0 * 0.12;
        }
        if (ballVy > 1) {
          ballY += ballVy * dt;
          ballVy *= 0.96;
          if (ballY > 160) {
            ballY = 100.0;
            ballVy = 0.0;
          }
        }
        renderKicker();
      }

      requestAnimationFrame(tickKicker);
    }

    renderKicker();
    requestAnimationFrame(tickKicker);
    window.addEventListener("resize", renderKicker);
  }

  // -------------------------------------------------------------------------
  // 2. 3-WHEEL HOLONOMIC OMNI-DRIVE KINEMATICS SANDBOX
  // -------------------------------------------------------------------------
  function initOmniSim() {
    const canvas = document.getElementById("omni-canvas");
    const sVx = document.getElementById("omni-vx");
    const sVy = document.getElementById("omni-vy");
    const sOm = document.getElementById("omni-omega");
    const vVx = document.getElementById("omni-vx-val");
    const vVy = document.getElementById("omni-vy-val");
    const vOm = document.getElementById("omni-omega-val");

    const COS60 = 0.5;
    const SIN60 = 0.8660254;
    const WHEEL_R = 0.024;
    const ROBOT_R = 0.069;
    const MAX_RAD_S = 31.4;
    const PWM_CAP = 70.0; // 70% cap on 8.4V LiPo

    let rx = 0, ry = 0, rHeading = 0;
    const trail = [];

    function computeWheels(vx, vy, om) {
      const vw = [
        COS60 * vx - SIN60 * vy + ROBOT_R * om,
        -1.0 * vx + 0.0 * vy + ROBOT_R * om,
        COS60 * vx + SIN60 * vy + ROBOT_R * om,
      ];
      let rads = vw.map((v) => v / WHEEL_R);
      const maxAbs = Math.max(...rads.map(Math.abs));
      if (maxAbs > MAX_RAD_S && maxAbs > 1e-4) {
        const sc = MAX_RAD_S / maxAbs;
        rads = rads.map((w) => w * sc);
      }
      return rads;
    }

    function updateTelemetry(vx, vy, om, rads) {
      vVx.textContent = `${vx.toFixed(2)} m/s`;
      vVy.textContent = `${vy.toFixed(2)} m/s`;
      vOm.textContent = `${om.toFixed(1)} rad/s`;

      rads.forEach((w, idx) => {
        const i = idx + 1;
        const pct = Math.min(100, (Math.abs(w) / MAX_RAD_S) * 100);
        const pwm = (pct / 100) * PWM_CAP;
        document.getElementById(`m${i}-rad`).textContent = `${w >= 0 ? "+" : ""}${w.toFixed(1)} rad/s (${pwm.toFixed(0)}% PWM)`;
        const bar = document.getElementById(`m${i}-bar`);
        bar.style.width = `${pct.toFixed(1)}%`;
        bar.style.background = w >= 0
          ? "linear-gradient(90deg, #38bdf8, #10b981)"
          : "linear-gradient(90deg, #f59e0b, #f43f5e)";
      });
    }

    // Presets
    document.querySelectorAll("[data-omni-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = btn.getAttribute("data-omni-preset");
        if (p === "fwd") { sVx.value = 0; sVy.value = 0.55; sOm.value = 0; }
        else if (p === "strafe") { sVx.value = 0.55; sVy.value = 0; sOm.value = 0; }
        else if (p === "spin") { sVx.value = 0; sVy.value = 0; sOm.value = 4.5; }
        else if (p === "orbit") { sVx.value = 0.42; sVy.value = 0.15; sOm.value = -2.2; }
        else if (p === "stop") { sVx.value = 0; sVy.value = 0; sOm.value = 0; }
      });
    });

    document.getElementById("omni-reset-btn").addEventListener("click", () => {
      rx = 0; ry = 0; rHeading = 0; trail.length = 0;
    });

    let lastTs = performance.now();
    function tickOmni(ts) {
      const dt = Math.min(0.05, (ts - lastTs) / 1000);
      lastTs = ts;

      const vx = parseFloat(sVx.value);
      const vy = parseFloat(sVy.value);
      const om = parseFloat(sOm.value);
      const rads = computeWheels(vx, vy, om);
      updateTelemetry(vx, vy, om, rads);

      // Integrate robot pose on virtual 2.0m x 1.5m arena (world coordinates in meters)
      const cH = Math.cos(rHeading);
      const sH = Math.sin(rHeading);
      // Robot frame: +Y forward, +X right; heading 0 faces UP (+Y)
      const wxVel = vx * cH + vy * sH;
      const wyVel = -vx * sH + vy * cH;
      rx += wxVel * dt;
      ry += wyVel * dt;
      rHeading += om * dt;

      if (Math.abs(rx) > 0.88) rx = -Math.sign(rx) * 0.88;
      if (Math.abs(ry) > 0.62) ry = -Math.sign(ry) * 0.62;

      if (Math.hypot(vx, vy) > 0.02 || Math.abs(om) > 0.1) {
        trail.push([rx, ry]);
        if (trail.length > 90) trail.shift();
      }

      const { ctx, w, h } = fitCanvas(canvas, canvas.clientWidth || 680, 340);
      ctx.clearRect(0, 0, w, h);

      // Map arena meters [-1.0, 1.0] x [-0.72, 0.72]
      const scale = Math.min(w / 2.0, h / 1.44);
      const cx = w / 2, cy = h / 2;
      const pxOf = (x, y) => [cx + x * scale, cy - y * scale];

      // Arena grid
      ctx.strokeStyle = "rgba(16, 185, 129, 0.14)";
      ctx.lineWidth = 1;
      for (let gx = -0.8; gx <= 0.81; gx += 0.2) {
        const [px] = pxOf(gx, 0);
        ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, h); ctx.stroke();
      }
      for (let gy = -0.6; gy <= 0.61; gy += 0.2) {
        const [, py] = pxOf(0, gy);
        ctx.beginPath(); ctx.moveTo(0, py); ctx.lineTo(w, py); ctx.stroke();
      }

      // Trail
      if (trail.length > 1) {
        ctx.strokeStyle = "rgba(56,189,248,0.45)";
        ctx.lineWidth = 2;
        ctx.beginPath();
        trail.forEach(([tx, ty], idx) => {
          const [px, py] = pxOf(tx, ty);
          if (idx === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.stroke();
      }

      // Draw Robot at (rx, ry, rHeading)
      const [rPx, rPy] = pxOf(rx, ry);
      const rRadiusPx = 0.085 * scale * 1.6; // scaled cleanly for crisp wheel visibility
      ctx.save();
      ctx.translate(rPx, rPy);
      ctx.rotate(rHeading);

      // Outer 170mm shell
      ctx.beginPath();
      ctx.arc(0, 0, rRadiusPx, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(15, 23, 42, 0.92)";
      ctx.fill();
      ctx.strokeStyle = "#cbd5e1";
      ctx.lineWidth = 2;
      ctx.stroke();

      // Front ball pocket notch (top = -Y canvas = +Y robot)
      ctx.fillStyle = "#f59e0b";
      ctx.fillRect(-10, -rRadiusPx - 2, 20, 6);

      // 3 Wheels at 60, 180, 300 deg CW from top (+Y)
      const angles = [60, 180, 300];
      angles.forEach((deg, idx) => {
        const rad = (deg * Math.PI) / 180;
        const wx = Math.sin(rad) * (rRadiusPx * 0.78);
        const wy = -Math.cos(rad) * (rRadiusPx * 0.78);
        ctx.save();
        ctx.translate(wx, wy);
        ctx.rotate(rad);
        ctx.fillStyle = "#334155";
        ctx.strokeStyle = "#94a3b8";
        ctx.lineWidth = 1.4;
        ctx.fillRect(-13, -5, 26, 10);
        ctx.strokeRect(-13, -5, 26, 10);

        // Velocity vector along wheel tangent (+X in rotated frame)
        const vNorm = rads[idx] / MAX_RAD_S;
        if (Math.abs(vNorm) > 0.03) {
          ctx.strokeStyle = vNorm >= 0 ? "#10b981" : "#f43f5e";
          ctx.lineWidth = 2.6;
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.lineTo(vNorm * 34, 0);
          ctx.stroke();
        }
        ctx.restore();

        ctx.fillStyle = "#94a3b8";
        ctx.font = "10px JetBrains Mono, monospace";
        ctx.fillText(`M${idx + 1}`, wx - 7, wy + 3);
      });

      // White top disc indicator
      ctx.beginPath();
      ctx.arc(0, rRadiusPx * 0.35, rRadiusPx * 0.28, 0, Math.PI * 2);
      ctx.fillStyle = "#f8fafc";
      ctx.fill();

      // Desired translational velocity vector
      if (Math.hypot(vx, vy) > 0.02) {
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(vx * 55, -vy * 55);
        ctx.stroke();
      }

      ctx.restore();
      requestAnimationFrame(tickOmni);
    }

    requestAnimationFrame(tickOmni);
  }

  // -------------------------------------------------------------------------
  // 3. MULTI-ROBOT VYUHA STRATEGY & FAULT-TOLERANCE SIMULATOR
  // -------------------------------------------------------------------------
  function initVyuhaSim() {
    const canvas = document.getElementById("vyuha-canvas");
    const btnAuto = document.getElementById("vyuha-auto-btn");
    const btnR3 = document.getElementById("vyuha-r3-btn");
    const btnComms = document.getElementById("vyuha-comms-btn");
    const selForm = document.getElementById("vyuha-form-select");
    const btnReset = document.getElementById("vyuha-reset-btn");

    const rdForm = document.getElementById("rd-vyuha-form");
    const rdMode = document.getElementById("rd-vyuha-mode");
    const rdRoles = [
      document.getElementById("rd-r1-role"),
      document.getElementById("rd-r2-role"),
      document.getElementById("rd-r3-role"),
    ];

    const FIELD_W = 182.0, FIELD_L = 243.0;
    const ROBOT_R = 8.5, BALL_R = 2.1;
    const FORM_NAMES = ["GARUDA (Attack)", "KŪRMA (Defense)", "CHAKRA (Rotating)"];
    const ROLE_NAMES = ["Rakshaka (Keeper)", "Yoddha (Striker)", "Sutradhara (Support)"];
    const ROLE_COLS = ["#38bdf8", "#f43f5e", "#10b981"];

    let autoScript = true;
    let simTime = 0;
    let r3Alive = true;
    let commsOk = true;
    let manualForm = "auto";
    let draggingBall = false;

    let robots = [];
    let ball = [15, 0];
    let ballV = [-8, 14];
    let formation = 2;
    let lastFormT = 0;
    let lastRoleT = 0;
    let kickCooldown = 0;

    function resetSim() {
      simTime = 0;
      r3Alive = true;
      commsOk = true;
      formation = 2;
      lastFormT = 0;
      lastRoleT = 0;
      kickCooldown = 0;
      ball = [15, 0];
      ballV = [-8, 14];
      robots = [
        { id: 1, x: 20, y: -30, vx: 0, vy: 0, role: 1, trail: [] },
        { id: 2, x: -10, y: -78, vx: 0, vy: 0, role: 0, trail: [] },
        { id: 3, x: -35, y: 15, vx: 0, vy: 0, role: 2, trail: [] },
      ];
      syncButtons();
    }

    function syncButtons() {
      btnAuto.textContent = autoScript ? "Scripted Match: ON" : "Interactive Ball Drag";
      btnAuto.className = autoScript ? "btn btn-cyan active" : "btn";
      btnR3.textContent = r3Alive ? "Robot 3: ONLINE" : "Robot 3: OFFLINE (2-Bot Fallback)";
      btnR3.className = r3Alive ? "btn" : "btn btn-danger";
      btnComms.textContent = commsOk ? "ESP-NOW Comms: OK" : "ESP-NOW Comms: LOST (Failsafe)";
      btnComms.className = commsOk ? "btn" : "btn btn-danger";
    }

    btnAuto.addEventListener("click", () => {
      autoScript = !autoScript;
      if (!autoScript) { ballV = [0, 0]; }
      syncButtons();
    });
    btnR3.addEventListener("click", () => {
      autoScript = false;
      r3Alive = !r3Alive;
      syncButtons();
    });
    btnComms.addEventListener("click", () => {
      autoScript = false;
      commsOk = !commsOk;
      syncButtons();
    });
    selForm.addEventListener("change", () => {
      manualForm = selForm.value;
    });
    btnReset.addEventListener("click", resetSim);

    // Ball dragging on canvas
    function canvasToField(evt) {
      const rect = canvas.getBoundingClientRect();
      const px = evt.clientX - rect.left;
      const py = evt.clientY - rect.top;
      const pad = 16;
      const scale = Math.min((rect.width - 2 * pad) / FIELD_W, (rect.height - 2 * pad) / FIELD_L);
      const fx = (px - rect.width / 2) / scale;
      const fy = (rect.height / 2 - py) / scale;
      return [
        Math.max(-FIELD_W / 2 + BALL_R, Math.min(FIELD_W / 2 - BALL_R, fx)),
        Math.max(-FIELD_L / 2 + BALL_R, Math.min(FIELD_L / 2 - BALL_R, fy)),
      ];
    }

    canvas.addEventListener("pointerdown", (e) => {
      const [fx, fy] = canvasToField(e);
      if (Math.hypot(fx - ball[0], fy - ball[1]) < 24 || !autoScript) {
        draggingBall = true;
        autoScript = false;
        ball = [fx, fy];
        ballV = [0, 0];
        syncButtons();
      }
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!draggingBall) return;
      ball = canvasToField(e);
      ballV = [0, 0];
    });
    window.addEventListener("pointerup", () => { draggingBall = false; });

    function arbitrateFormation(prev, by, dtSince) {
      if (manualForm !== "auto") return [parseInt(manualForm, 10), false];
      if (dtSince < 1.2) return [prev, false];
      let nxt = prev;
      if (prev === 1 && by > -10 + 25) nxt = 2;
      else if (prev === 0 && by < 25 - 25) nxt = 2;
      else if (prev === 2) {
        if (by > 25 + 25) nxt = 0;
        else if (by < -20 - 25) nxt = 1;
      }
      return [nxt, nxt !== prev];
    }

    function computeTarget(role, form, bx, by) {
      if (role === 0) {
        return [Math.max(-28, Math.min(28, bx * 0.55)), form === 1 ? -82 : -74];
      }
      if (role === 1) {
        return [bx, Math.max(-95, by - 9)];
      }
      if (form === 0) return [bx >= 0 ? -46 : 46, Math.min(70, by + 12)];
      if (form === 1) return [bx >= 0 ? -24 : 24, -48];
      return [-bx * 0.65, Math.max(-38, by - 30)];
    }

    function stepVyuha(dt) {
      const prevT = simTime;
      simTime += dt;
      kickCooldown = Math.max(0, kickCooldown - dt);

      if (autoScript) {
        const cycleT = simTime % 20.0;
        const prevCycle = prevT % 20.0;
        if (cycleT < prevCycle) {
          resetSim();
          return;
        }
        if (prevCycle < 4.0 && cycleT >= 4.0) {
          ball = [-25, 5]; ballV = [-12, -18]; kickCooldown = 0.8;
        } else if (prevCycle < 8.2 && cycleT >= 8.2) {
          ball = [22, -60]; ballV = [-10, -24]; kickCooldown = 0.8;
        } else if (prevCycle < 12.2 && cycleT >= 12.2) {
          r3Alive = false; ball = [-15, 15]; ballV = [10, 32]; kickCooldown = 0.6;
          syncButtons();
        } else if (prevCycle < 16.0 && cycleT >= 16.0) {
          commsOk = false;
          syncButtons();
        }
      }

      if (!draggingBall) {
        ball[0] += ballV[0] * dt;
        ball[1] += ballV[1] * dt;
        ballV[0] *= 0.982;
        ballV[1] *= 0.982;
        if (Math.abs(ball[0]) > FIELD_W / 2 - BALL_R) {
          ball[0] = Math.sign(ball[0]) * (FIELD_W / 2 - BALL_R);
          ballV[0] *= -0.75;
        }
        if (Math.abs(ball[1]) > FIELD_L / 2 - BALL_R) {
          ball[1] = Math.sign(ball[1]) * (FIELD_L / 2 - BALL_R);
          ballV[1] *= -0.75;
        }
      }

      const active = robots.filter((r) => r.id !== 3 || r3Alive);

      if (commsOk) {
        const [nf, changed] = arbitrateFormation(formation, ball[1], simTime - lastFormT);
        if (changed) { formation = nf; lastFormT = simTime; }
      } else {
        formation = 1;
      }

      // Roles
      if (!commsOk) {
        active.forEach((r) => {
          const d = Math.hypot(ball[0] - r.x, ball[1] - r.y);
          r.role = (r.id === 1 || d < 60) ? 1 : 0;
        });
      } else if (simTime - lastRoleT >= 0.8 && active.length > 0) {
        const keeper = active.reduce((a, b) => (a.y <= b.y ? a : b));
        const rem = active.filter((r) => r.id !== keeper.id);
        let changed = false;
        const assign = { [keeper.id]: 0 };
        if (rem.length > 0) {
          const score = (r) => {
            let d = Math.hypot(ball[0] - r.x, ball[1] - r.y);
            if (r.role === 1) d -= 20.0;
            if (formation === 2) {
              const phaseId = (Math.floor(simTime / 3.5) % 3) + 1;
              if (r.id === phaseId) d -= 26.0;
            }
            return d;
          };
          const striker = rem.reduce((a, b) => (score(a) <= score(b) ? a : b));
          assign[striker.id] = 1;
          rem.forEach((r) => { if (r.id !== striker.id) assign[r.id] = 2; });
        }
        active.forEach((r) => {
          if (r.role !== assign[r.id]) changed = true;
          r.role = assign[r.id];
        });
        if (changed) lastRoleT = simTime;
      }

      // Move robots
      active.forEach((r) => {
        const [tx, ty] = computeTarget(r.role, formation, ball[0], ball[1]);
        const dx = tx - r.x, dy = ty - r.y;
        const dist = Math.hypot(dx, dy);
        if (dist > 1.0) {
          const spd = Math.min(52.0, dist * 2.2);
          r.vx = (spd * dx) / dist;
          r.vy = (spd * dy) / dist;
        } else {
          r.vx = 0; r.vy = 0;
        }
        active.forEach((other) => {
          if (other.id === r.id) return;
          const ox = r.x - other.x, oy = r.y - other.y;
          const od = Math.hypot(ox, oy);
          if (od > 0.1 && od < 22.0) {
            const push = (22.0 - od) * 3.0;
            r.vx += (push * ox) / od;
            r.vy += (push * oy) / od;
          }
        });
        r.x = Math.max(-FIELD_W / 2 + ROBOT_R, Math.min(FIELD_W / 2 - ROBOT_R, r.x + r.vx * dt));
        r.y = Math.max(-FIELD_L / 2 + ROBOT_R, Math.min(FIELD_L / 2 - ROBOT_R, r.y + r.vy * dt));
        r.trail.push([r.x, r.y]);
        if (r.trail.length > 50) r.trail.shift();

        if (!draggingBall && kickCooldown <= 0 && r.role === 1 && Math.hypot(ball[0] - r.x, ball[1] - r.y) < ROBOT_R + BALL_R + 1.5) {
          const ang = Math.atan2(-ball[0], FIELD_L / 2 - ball[1]);
          ballV = [120 * Math.sin(ang), 120 * Math.cos(ang)];
          kickCooldown = 0.65;
        }
      });
    }

    function drawVyuha() {
      const { ctx, w, h } = fitCanvas(canvas, canvas.clientWidth || 540, 440);
      ctx.clearRect(0, 0, w, h);

      const pad = 16;
      const scale = Math.min((w - 2 * pad) / FIELD_W, (h - 2 * pad) / FIELD_L);
      const toPx = (fx, fy) => [w / 2 + fx * scale, h / 2 - fy * scale];

      // Turf
      const [fx0, fyTop] = toPx(-FIELD_W / 2, FIELD_L / 2);
      ctx.fillStyle = "#114b27";
      ctx.fillRect(fx0, fyTop, FIELD_W * scale, FIELD_L * scale);

      // Field lines
      ctx.strokeStyle = "rgba(255,255,255,0.72)";
      ctx.lineWidth = 1.6;
      ctx.strokeRect(fx0, fyTop, FIELD_W * scale, FIELD_L * scale);
      const [ml1, my] = toPx(-FIELD_W / 2, 0);
      const [ml2] = toPx(FIELD_W / 2, 0);
      ctx.beginPath(); ctx.moveTo(ml1, my); ctx.lineTo(ml2, my); ctx.stroke();

      // Center circle
      ctx.beginPath();
      ctx.arc(w / 2, h / 2, 30 * scale, 0, Math.PI * 2);
      ctx.stroke();

      // Penalty boxes & goal labels
      const [gx, gTopY] = toPx(-35, FIELD_L / 2);
      ctx.strokeRect(gx, gTopY, 70 * scale, 22 * scale);
      const [, gBotY] = toPx(-35, -FIELD_L / 2 + 22);
      ctx.strokeRect(gx, gBotY, 70 * scale, 22 * scale);

      ctx.fillStyle = "rgba(255,255,255,0.45)";
      ctx.font = "10px Inter, sans-serif";
      ctx.fillText("OPPONENT GOAL (+Y)", w / 2 - 48, fyTop + 13);
      ctx.fillText("OWN GOAL (-Y)", w / 2 - 36, fyTop + FIELD_L * scale - 6);

      // Trails & Robots
      robots.forEach((r, idx) => {
        const alive = r.id !== 3 || r3Alive;
        if (!alive) {
          const [rx, ry] = toPx(r.x, r.y);
          ctx.strokeStyle = "#f43f5e";
          ctx.lineWidth = 2.4;
          ctx.beginPath();
          ctx.moveTo(rx - 7, ry - 7); ctx.lineTo(rx + 7, ry + 7);
          ctx.moveTo(rx + 7, ry - 7); ctx.lineTo(rx - 7, ry + 7);
          ctx.stroke();
          rdRoles[idx].textContent = `R${r.id}: OFFLINE`;
          return;
        }
        if (r.trail.length > 1) {
          ctx.strokeStyle = ROLE_COLS[r.role] + "55";
          ctx.lineWidth = 2;
          ctx.beginPath();
          r.trail.forEach(([tx, ty], i) => {
            const [px, py] = toPx(tx, ty);
            if (i === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          });
          ctx.stroke();
        }
        const [rx, ry] = toPx(r.x, r.y);
        ctx.beginPath();
        ctx.arc(rx, ry, ROBOT_R * scale, 0, Math.PI * 2);
        ctx.fillStyle = ROLE_COLS[r.role];
        ctx.fill();
        ctx.strokeStyle = "#f8fafc";
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 10px JetBrains Mono, monospace";
        ctx.fillText(`R${r.id}`, rx - 6, ry + 3);
        rdRoles[idx].textContent = `R${r.id}: ${ROLE_NAMES[r.role]}`;
      });

      // Golf Ball
      const [bx, by] = toPx(ball[0], ball[1]);
      ctx.beginPath();
      ctx.arc(bx, by, Math.max(4.5, BALL_R * scale * 1.4), 0, Math.PI * 2);
      ctx.fillStyle = "#f97316";
      ctx.fill();
      ctx.strokeStyle = "#fed7aa";
      ctx.lineWidth = 1.5;
      ctx.stroke();

      rdForm.textContent = FORM_NAMES[formation];
      rdMode.textContent = !commsOk
        ? "LOST-COMM FAILSAFE"
        : !r3Alive
          ? "2-ROBOT FALLBACK"
          : autoScript
            ? `SCRIPT t=${(simTime % 20).toFixed(1)}s`
            : "INTERACTIVE DRAG";
    }

    resetSim();
    let lastTs = performance.now();
    function tickVyuha(ts) {
      const dt = Math.min(0.05, (ts - lastTs) / 1000);
      lastTs = ts;
      stepVyuha(dt);
      drawVyuha();
      requestAnimationFrame(tickVyuha);
    }
    requestAnimationFrame(tickVyuha);
  }

  // -------------------------------------------------------------------------
  // 4. INTERACTIVE 3D CAD ASSEMBLY VIEWER (Three.js STL)
  // -------------------------------------------------------------------------
  async function initCadViewer() {
    const container = document.getElementById("cad-3d-container");
    const statusEl = document.getElementById("cad-load-status");
    const explodeSlider = document.getElementById("cad-explode-slider");
    const explodeVal = document.getElementById("cad-explode-val");
    const btnShell = document.getElementById("cad-shell-btn");
    const tab3d = document.getElementById("cad-tab-3d");
    const tabRenders = document.getElementById("cad-tab-renders");
    const view3dWrap = document.getElementById("cad-view-3d");
    const viewRendersWrap = document.getElementById("cad-view-renders");

    tab3d.addEventListener("click", () => {
      tab3d.classList.add("active");
      tabRenders.classList.remove("active");
      view3dWrap.classList.remove("hidden");
      viewRendersWrap.classList.add("hidden");
    });
    tabRenders.addEventListener("click", () => {
      tabRenders.classList.add("active");
      tab3d.classList.remove("active");
      viewRendersWrap.classList.remove("hidden");
      view3dWrap.classList.add("hidden");
    });

    try {
      const THREE = await import("three");
      const { OrbitControls } = await import("three/addons/controls/OrbitControls.js");
      const { STLLoader } = await import("three/addons/loaders/STLLoader.js");

      const scene = new THREE.Scene();
      const w = container.clientWidth || 720;
      const h = container.clientHeight || 470;
      const camera = new THREE.PerspectiveCamera(40, w / h, 1, 2500);
      camera.position.set(280, 245, 290);

      const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
      renderer.setSize(w, h);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      container.insertBefore(renderer.domElement, container.firstChild);

      const controls = new OrbitControls(camera, renderer.domElement);
      controls.target.set(0, 102, 0);
      controls.enableDamping = true;

      // Studio lighting
      scene.add(new THREE.AmbientLight(0xdbeafe, 0.85));
      const key = new THREE.DirectionalLight(0xffffff, 1.35);
      key.position.set(160, 280, 190);
      scene.add(key);
      const rim = new THREE.DirectionalLight(0x38bdf8, 0.65);
      rim.position.set(-180, 120, -140);
      scene.add(rim);

      // Subtle floor grid
      const grid = new THREE.GridHelper(320, 16, 0x334155, 0x1e293b);
      scene.add(grid);

      // CAD parts: Z-up in CadQuery -> rotate group -90 deg X so CAD +Z becomes Three.js +Y
      const cadGroup = new THREE.Group();
      cadGroup.rotation.x = -Math.PI / 2;
      scene.add(cadGroup);

      const parts = [
        { file: "base_plate.stl", color: 0x334155, dz: 0 },
        { file: "drive_motor_mount_m1.stl", color: 0x475569, dz: 18 },
        { file: "drive_motor_mount_m2.stl", color: 0x475569, dz: 18 },
        { file: "drive_motor_mount_m3.stl", color: 0x475569, dz: 18 },
        { file: "kicker_motor_mount.stl", color: 0x475569, dz: 28 },
        { file: "kicker_bulkhead.stl", color: 0x64748b, dz: 42 },
        { file: "snail_cam.stl", color: 0xf59e0b, dz: 55 },
        { file: "rocker_arm.stl", color: 0x38bdf8, dz: 62 },
        { file: "coupler_link.stl", color: 0x10b981, dz: 62 },
        { file: "striker.stl", color: 0xe2e8f0, dz: 62 },
        { file: "battery_bay.stl", color: 0x1e293b, dz: 105 },
        { file: "electronics_deck.stl", color: 0x0f766e, dz: 155 },
        { file: "camera_mount.stl", color: 0x475569, dz: 205 },
        { file: "shell.stl", color: 0x1f2937, dz: 215, isShell: true },
        { file: "top_disc.stl", color: 0xf8fafc, dz: 275 },
        { file: "handle.stl", color: 0x334155, dz: 310 },
      ];

      const loader = new STLLoader();
      const loadedMeshes = [];
      let shellMat = null;
      let loadedCount = 0;

      for (const p of parts) {
        loader.load(
          `./cad/stl/${p.file}`,
          (geo) => {
            const mat = new THREE.MeshStandardMaterial({
              color: p.color,
              roughness: p.isShell ? 0.55 : 0.42,
              metalness: 0.12,
              transparent: !!p.isShell,
              opacity: p.isShell ? 0.45 : 1.0,
              depthWrite: !p.isShell,
            });
            if (p.isShell) shellMat = mat;
            const mesh = new THREE.Mesh(geo, mat);
            mesh.userData.explodeDz = p.dz;
            cadGroup.add(mesh);
            loadedMeshes.push(mesh);
            loadedCount++;
            statusEl.textContent = loadedCount === parts.length
              ? `16/16 STL Parts Loaded`
              : `Loading STL (${loadedCount}/${parts.length})...`;
            if (loadedCount === parts.length) {
              statusEl.style.color = "#6ee7b7";
            }
          },
          undefined,
          () => {
            statusEl.textContent = "STL load requires HTTP server (use Renders tab for local file://)";
          }
        );
      }

      explodeSlider.addEventListener("input", () => {
        const f = parseFloat(explodeSlider.value) / 100;
        explodeVal.textContent = `${explodeSlider.value}%`;
        loadedMeshes.forEach((m) => {
          m.position.z = m.userData.explodeDz * f;
        });
      });

      let shellMode = 1; // 0=opaque, 1=xray, 2=hidden
      btnShell.addEventListener("click", () => {
        shellMode = (shellMode + 1) % 3;
        if (shellMat) {
          if (shellMode === 0) {
            shellMat.transparent = false; shellMat.opacity = 1.0; shellMat.depthWrite = true; shellMat.visible = true;
            btnShell.textContent = "Shell: Opaque";
          } else if (shellMode === 1) {
            shellMat.transparent = true; shellMat.opacity = 0.42; shellMat.depthWrite = false; shellMat.visible = true;
            btnShell.textContent = "Shell: X-Ray (42%)";
          } else {
            shellMat.visible = false;
            btnShell.textContent = "Shell: Hidden";
          }
        }
      });

      document.querySelectorAll("[data-cad-cam]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const v = btn.getAttribute("data-cad-cam");
          controls.target.set(0, 102, 0);
          if (v === "iso") camera.position.set(280, 245, 290);
          else if (v === "top") camera.position.set(0, 420, 1);
          else if (v === "front") camera.position.set(0, 105, -390);
          else if (v === "side") camera.position.set(390, 105, 0);
          controls.update();
        });
      });

      function animate3D() {
        requestAnimationFrame(animate3D);
        controls.update();
        renderer.render(scene, camera);
      }
      animate3D();

      window.addEventListener("resize", () => {
        const nw = container.clientWidth || 720;
        const nh = container.clientHeight || 470;
        camera.aspect = nw / nh;
        camera.updateProjectionMatrix();
        renderer.setSize(nw, nh);
      });
    } catch (err) {
      console.warn("3D viewer unavailable (likely offline), switching to Renders gallery:", err);
      statusEl.textContent = "Offline mode — showing static CAD renders";
      tabRenders.click();
    }
  }

  // Media toggles for static plot comparisons
  function initMediaToggles() {
    document.querySelectorAll("[data-toggle-pair]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-toggle-pair");
        const el = document.getElementById(targetId);
        if (el) el.classList.toggle("hidden");
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initKickerSim();
    initOmniSim();
    initVyuhaSim();
    initCadViewer();
    initMediaToggles();
  });
})();
