import { useId } from "react";
import type { Family, Specs } from "./types";
export function Mark() {
  return (
    <svg className="mark" viewBox="0 0 40 40" aria-hidden="true">
      <path
        d="M19 1Q20 0.4 21 1L36 9.4Q37.6 10.3 37.6 12V28Q37.6 29.6 36 30.5L21.2 39Q20 39.6 18.7 39L4 30.5Q2.4 29.6 2.4 28V12Q2.4 10.2 4 9.4Z"
        fill="currentColor"
      />
      <path
        d="M8 14.8 31 9v4.9l-23 5.8zm4.5 6.4 16-4v4.6l-16 4zm2.8 6.6 10.4-2.6v4l-10.4 2.7z"
        fill="white"
      />
    </svg>
  );
}
const hexagon = (cx: number, cy: number, r: number, angle = 0) =>
  Array.from({ length: 6 }, (_, i) =>
    [
      cx + Math.cos((i * Math.PI) / 3 + angle) * r,
      cy + Math.sin((i * Math.PI) / 3 + angle) * r,
    ].join(","),
  ).join(" ");
function Shape({
  family,
  x,
  y,
  length,
  lite = false,
}: {
  family: Family;
  x: number;
  y: number;
  length: number;
  lite?: boolean;
}) {
  const uid = "p" + useId().replace(/[^a-zA-Z0-9]/g, "");
  const isRing = family === "nut" || family === "washer";
  const fill = "url(#" + uid + ")";
  const d = family === "washer" ? 7 : family === "nut" ? 26 : 33;
  const n = Math.max(3, Math.floor((length - 6) / 6));
  return (
    <g
      transform={"translate(" + x + " " + y + ")"}
      stroke="currentColor"
      fill="none"
      strokeWidth={lite ? 2.4 : 1.45}
      strokeLinejoin="round"
    >
      <defs>
        <linearGradient id={uid} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={lite ? "#a0aec4" : "#c4d8fc"} />
          <stop offset=".23" stopColor="#fff" />
          <stop offset=".54" stopColor={lite ? "#c9d3e1" : "#edf5ff"} />
          <stop offset=".82" stopColor={lite ? "#899bb7" : "#c1d6fc"} />
          <stop offset="1" stopColor={lite ? "#c2ccdd" : "#f4f8ff"} />
        </linearGradient>
      </defs>
      {isRing ? (
        <g>
          <rect x={-d / 2} y={-33} width={d} height={66} rx="2" fill={fill} />
          {family === "nut" && (
            <path d="M-13-17H13 M-13 17H13 M-10-32Q-16-29-10-17Q-16 0-10 17Q-16 29-10 32 M10-32Q16-29 10-17Q16 0 10 17Q16 29 10 32" />
          )}
          <path
            d={"M" + -d / 2 + "-13h" + d + " M" + -d / 2 + " 13h" + d}
            strokeDasharray="4 3"
          />
        </g>
      ) : (
        <>
          <path d={"M0-18 H" + (length - 4) + "l4 4v28l-4 4H0Z"} fill={fill} />
          <path
            d={"M0-14 H" + (length - 2) + "M0 14 H" + (length - 2)}
            opacity=".7"
          />
          {Array.from({ length: n }, (_, i) => {
            const a = length - 5 - (i * (length - 7)) / n;
            return (
              <path
                key={i}
                d={"M" + a + "-18l-6 36m6-36 1.4 4-4.4 28-3 4"}
                strokeWidth={lite ? 1.7 : 0.95}
              />
            );
          })}
          {family === "socket" && (
            <g>
              <path d="M0-31H-30l-3 3v56l3 3H0Z" fill={fill} />
              <path
                d="M-30-31v62M-33-15h14v30h-14M-19-15l5 15-5 15M-33 0h19"
                strokeDasharray="4 2"
              />
              {Array.from({ length: 9 }, (_, i) => (
                <path
                  key={i}
                  d={"M-29 " + (-27 + i * 6.7) + "H-3"}
                  opacity=".24"
                  strokeWidth="1"
                />
              ))}
            </g>
          )}
          {family === "hex" && (
            <g>
              <path d="M0-32H-23l-4 6v52l4 6H0Z" fill={fill} />
              <path d="M-23-32Q-31-24-23-16H0M-23 32Q-31 24-23 16H0M-23-16Q-31 0-23 16" />
            </g>
          )}
          {family === "button" && (
            <g>
              <path d="M0-31H-4Q-22-26-22-12V12Q-22 26-4 31H0Z" fill={fill} />
              <path d="M-22-9h12v18h-12" strokeDasharray="4 3" />
            </g>
          )}
          {family === "countersunk" && (
            <g>
              <path d="M0-18L-18-36H-22V36H-18L0 18Z" fill={fill} />
              <path d="M-22-12h12v24h-12" strokeDasharray="4 3" />
            </g>
          )}
        </>
      )}
    </g>
  );
}
function EndView({
  kind,
  x,
  y,
  scale = 1,
}: {
  kind: Family;
  x: number;
  y: number;
  scale?: number;
}) {
  const angled = kind === "hex" || kind === "nut";
  const ring = kind === "washer" || kind === "nut";
  return (
    <g
      transform={"translate(" + x + " " + y + ") scale(" + scale + ")"}
      stroke="currentColor"
      strokeWidth="1.4"
      fill="none"
    >
      {angled ? (
        <polygon points={hexagon(0, 0, 34.5, Math.PI / 6)} fill="#e4eeff" />
      ) : (
        <circle r="31" fill="#e4eeff" />
      )}
      <circle r={angled ? 29 : 28} fill="#f3f8ff" />
      {ring ? (
        <circle r="15" fill="#e3ecff" />
      ) : kind === "hex" ? (
        <circle r="17" strokeDasharray="4 3" />
      ) : (
        <polygon points={hexagon(0, 0, 16)} fill="#cedffe" />
      )}
      {kind === "socket" &&
        Array.from({ length: 40 }, (_, i) => (
          <path
            key={i}
            d="M0-28v-3"
            transform={"rotate(" + i * 9 + ")"}
            strokeWidth=".7"
          />
        ))}
      <path
        d="M-41 0H41M0-41V41"
        strokeDasharray="10 4 1 4"
        opacity=".6"
        strokeWidth=".9"
      />
    </g>
  );
}
export function Thumb({ family }: { family: Family | null }) {
  const kind = family || "socket";
  return (
    <svg viewBox="0 0 118 118" className="thumb" aria-hidden="true">
      {kind === "nut" || kind === "washer" ? (
        <EndView x={59} y={59} kind={kind} scale={1.42} />
      ) : (
        <g transform="rotate(-44,59,59)">
          <Shape family={kind} x={36} y={59} length={76} lite />
        </g>
      )}
    </svg>
  );
}
export function Drawing({ s }: { s: Specs }) {
  const family = s.family || "socket";
  const ring = family === "nut" || family === "washer";
  const l = Math.max(90, Math.min(193, 105 + (Number(s.length) || 20) * 1.75));
  const center = ring ? 164 : 178;
  const left = center - l / 2 + 12,
    right = left + l;
  const x = ring ? center : left;
  const y = 60;
  return (
    <svg className="drawing" viewBox="0 0 420 134" aria-hidden="true">
      <g stroke="currentColor" fill="none" strokeWidth="1">
        <Shape family={family} x={x} y={y} length={l} />
        <EndView
          kind={family}
          x={ring ? 270 : 349}
          y={y}
          scale={ring ? 1.13 : 1}
        />
        <path
          d={ring ? "M130 60H198" : "M" + (left - 48) + " 60H" + (right + 14)}
          opacity=".75"
          strokeDasharray="13 3 2 3"
        />
        {s.diameter && (
          <g transform={"translate(" + (ring ? 118 : left - 55) + " 60)"}>
            <path d="M0-18V18m-4-36h13m-13 36h13" />
            <path d="M0-18l-2.5 7h5zm0 36-2.5-7h5z" fill="currentColor" />
            <text transform="rotate(-90)" y="-8">
              {s.diameter}
            </text>
          </g>
        )}
        {!ring && s.length && (
          <g transform={"translate(" + left + " 109)"}>
            <path d={"M0-15V6 M" + l + "-27V6 M0 0H" + l} />
            <path
              d={"M0 0l7-2.5v5zM" + l + " 0l-7-2.5v5z"}
              fill="currentColor"
            />
            <text x={l / 2} y={16}>
              {s.length} mm
            </text>
          </g>
        )}
        {ring && (
          <text x="270" y="120">
            {s.diameter || ""}
          </text>
        )}
      </g>
    </svg>
  );
}
