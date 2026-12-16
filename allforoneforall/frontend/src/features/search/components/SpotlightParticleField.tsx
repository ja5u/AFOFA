import { useEffect, useRef } from "react";

type SpotlightParticleFieldProps = {
  pointerX: number | null;
  pointerY: number | null;
};

type Particle = {
  hx: number;
  hy: number;
  phase: number;
  jitterSize: number;
};

const PALETTE = [
  [37, 99, 235],   // Royal blue
  [79, 70, 229],   // Indigo
  [124, 58, 237],  // Violet
  [168, 85, 247],  // Purple
  [219, 39, 119],  // Rose / Magenta
  [225, 29, 72],   // Warm crimson accent
];

function sampleColor(angle: number, distRatio: number): [number, number, number] {
  // Smoothly cycle colors around the halo angle + subtle radial shift
  const normalized = (((angle / (Math.PI * 2)) + 1) % 1 + distRatio * 0.25) % 1;
  const scaled = normalized * PALETTE.length;
  const idxA = Math.floor(scaled) % PALETTE.length;
  const idxB = (idxA + 1) % PALETTE.length;
  const t = scaled - Math.floor(scaled);
  const a = PALETTE[idxA];
  const b = PALETTE[idxB];
  return [
    Math.round(a[0] + (b[0] - a[0]) * t),
    Math.round(a[1] + (b[1] - a[1]) * t),
    Math.round(a[2] + (b[2] - a[2]) * t),
  ];
}

export function SpotlightParticleField({ pointerX, pointerY }: SpotlightParticleFieldProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const targetRef = useRef<{ x: number; y: number; active: boolean }>({
    x: 0,
    y: 0,
    active: false,
  });

  useEffect(() => {
    if (pointerX !== null && pointerY !== null) {
      targetRef.current = { x: pointerX, y: pointerY, active: true };
    }
  }, [pointerX, pointerY]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let width = window.innerWidth;
    let height = window.innerHeight;
    let particles: Particle[] = [];

    const buildGrid = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const spacing = 28;
      const next: Particle[] = [];
      // Deterministic pseudo-random jitter so layout feels organic without flicker
      let seed = 1337;
      const rand = () => {
        seed = (seed * 16807) % 2147483647;
        return (seed - 1) / 2147483646;
      };

      for (let gx = -spacing; gx < width + spacing; gx += spacing) {
        for (let gy = -spacing; gy < height + spacing; gy += spacing) {
          next.push({
            hx: gx + (rand() - 0.5) * 18,
            hy: gy + (rand() - 0.5) * 18,
            phase: rand() * Math.PI * 2,
            jitterSize: 0.75 + rand() * 0.55,
          });
        }
      }
      particles = next;
      if (!targetRef.current.active) {
        targetRef.current.x = width * 0.5;
        targetRef.current.y = height * 0.44;
      }
    };

    buildGrid();
    window.addEventListener("resize", buildGrid);

    let smoothX = width * 0.5;
    let smoothY = height * 0.44;
    let rafId = 0;

    const renderFrame = (timeMs: number) => {
      const t = timeMs * 0.001;
      const target = targetRef.current;

      // Gentle ambient drift around center before user moves pointer
      const goalX = target.active
        ? target.x
        : width * 0.5 + Math.cos(t * 0.45) * Math.min(180, width * 0.14);
      const goalY = target.active
        ? target.y
        : height * 0.44 + Math.sin(t * 0.6) * 55;

      smoothX += (goalX - smoothX) * 0.12;
      smoothY += (goalY - smoothY) * 0.12;

      ctx.clearRect(0, 0, width, height);

      const maxHalo = Math.min(460, Math.max(300, width * 0.34));
      const innerClear = 70;
      const peakRadius = 185;

      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        const driftX = reducedMotion ? 0 : Math.cos(t * 0.9 + p.phase) * 2.2;
        const driftY = reducedMotion ? 0 : Math.sin(t * 0.8 + p.phase) * 2.2;
        const px = p.hx + driftX;
        const py = p.hy + driftY;

        const dx = px - smoothX;
        const dy = py - smoothY;
        const dist = Math.hypot(dx, dy);
        const angle = Math.atan2(dy, dx);

        // Bell-shaped intensity peaking in a halo ring around the pointer
        let intensity = 0;
        if (dist < maxHalo) {
          if (dist < innerClear) {
            intensity = (dist / innerClear) * 0.25;
          } else if (dist < peakRadius) {
            intensity = 0.25 + ((dist - innerClear) / (peakRadius - innerClear)) * 0.75;
          } else {
            const fade = 1 - (dist - peakRadius) / (maxHalo - peakRadius);
            intensity = Math.max(0, fade * fade);
          }
        }

        if (intensity > 0.06) {
          const [r, g, b] = sampleColor(angle, dist / maxHalo);
          const push = intensity * 7;
          const drawX = px + Math.cos(angle) * push;
          const drawY = py + Math.sin(angle) * push;
          const dashLen = (2.5 + intensity * 6.5) * p.jitterSize;
          const dashWidth = 1.4 + intensity * 1.9;
          const alpha = 0.14 + intensity * 0.78;

          ctx.save();
          ctx.translate(drawX, drawY);
          ctx.rotate(angle);
          ctx.strokeStyle = `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`;
          ctx.lineWidth = dashWidth;
          ctx.lineCap = "round";
          ctx.beginPath();
          ctx.moveTo(-dashLen * 0.5, 0);
          ctx.lineTo(dashLen * 0.5, 0);
          ctx.stroke();
          ctx.restore();
        } else {
          // Far-field subtle micro-specks so canvas retains airy depth
          ctx.fillStyle = "rgba(100, 116, 139, 0.22)";
          ctx.beginPath();
          ctx.arc(px, py, 0.9 * p.jitterSize, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      if (!reducedMotion) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    };

    rafId = window.requestAnimationFrame(renderFrame);

    return () => {
      window.removeEventListener("resize", buildGrid);
      window.cancelAnimationFrame(rafId);
    };
  }, []);

  return <canvas ref={canvasRef} className="spotlight-particles" aria-hidden="true" />;
}
