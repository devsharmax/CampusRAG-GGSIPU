import React from "react";
export default function Campus() {
  return (
    <svg className="scene" viewBox="0 0 520 168" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="sun" x2="0" y2="1">
          <stop stopColor="#ffda9b" />
          <stop offset="1" stopColor="#fff1df" />
        </linearGradient>
        <linearGradient id="haze" x2="0" y2="1">
          <stop stopColor="#e2ddff" />
          <stop offset="1" stopColor="#f8f6ff" />
        </linearGradient>
        <pattern
          id="windows"
          width="16"
          height="23"
          patternUnits="userSpaceOnUse"
          y="1"
        >
          <path d="M3 20V8a4 4 0 018 0v12z" fill="#c5bbff" stroke="#8271cc" />
          <path d="M7 5v15M3 10h8" stroke="#f5f3ff" />
        </pattern>
        <g id="tree">
          <path d="M0 0v-30" stroke="#816bc7" strokeWidth="3" />
          <path
            d="M0-14Q-14-14-11-31Q-8-51 0-54Q8-51 11-31Q14-14 0-14"
            fill="#cec5ff"
          />
          <path d="M0-14v-30m0 23 6-6m-6 2-6-7m6-2 4-5" stroke="#9886e0" />
        </g>
        <g id="wing" stroke="#8875ce" strokeWidth="1.3" strokeLinejoin="round">
          <path fill="#dbd4ff" d="M215 153H89v-40h126z" />
          <path fill="url(#windows)" d="M96 117h116v36H96z" />
          <path d="M85 113h132v-6H92zm26-6V88h104v19" fill="#edeaff" />
          <path d="M112 107V92h98v15" fill="url(#windows)" />
          <path d="M104 88h115V78h-98z" fill="#b9abfc" />
          <path d="M104 88h115m-128 25h124m-123 23h124" strokeWidth="3" />
          <path d="M156 153h-32V88h32z" fill="#f1eeff" />
          <path d="M120 88h40v-5l-20-14-20 14z" fill="#cfC5ff" />
          <path
            d="M130 150V99a4 4 0 018 0v51m4 0V99a4 4 0 018 0v51"
            fill="#a89ae8"
          />
          <use href="#tree" transform="translate(91 155) scale(1.22)" />
          <use href="#tree" transform="translate(69 155) scale(.8)" />
          <use href="#tree" transform="translate(169 155) scale(.68)" />
          <path
            d="M33 155q2-9 13-8 4-17 20-8 8-13 22-2 14-6 15 6 9-7 16 2 13-6 16 10"
            fill="#ded7ff"
          />
          <path
            d="M154 155q3-9 12-7 6-15 17-6 8-16 18 0 10-4 12 13"
            fill="#c7bcff"
          />
        </g>
      </defs>
      <circle cx="310" cy="88" r="59" fill="url(#sun)" />
      <path
        fill="url(#haze)"
        d="M9 154q15-40 33-34 6-30 32-16 6-42 43-31 25-46 71-24 22-1 57 18l80 32q30-43 75-30 27-3 35 35 20-16 38 15 22-3 36 35"
      />
      <g stroke="#ad9ce9" strokeWidth="1.7" strokeLinecap="round">
        <path d="M82 56h61m-48-4q6-11 17-7 11-22 26 1 9-2 13 5h15m208-5h33m-13-6q7-11 14-5 9-16 22 2h13M29 92h32m391-6h32" />
        <path
          stroke="#7564bd"
          d="M161 23q8-2 11 5 2-6 10-7m-45 11q5-1 7 4 3-5 8-5m196-13q6-2 9 4 2-5 8-6"
        />
      </g>
      <use href="#wing" />
      <use href="#wing" transform="translate(520) scale(-1 1)" />
      <g stroke="#715ac3" strokeWidth="1.5" strokeLinejoin="round">
        <path d="M260 36V3" strokeWidth="2" />
        <path fill="#896bef" d="M261 4q12 5 25 1l-9 6 7 5q-16 4-23 0z" />
        <path d="M232 90V59q0-21 28-30 28 9 28 30v31" fill="#d7ceff" />
        <path d="M246 61q0-20 14-32 14 12 14 32m-14 0V30" />
        <path d="M227 59h66v5h-66zM236 64h48v32h-48z" fill="#f8f6ff" />
        <circle cx="260" cy="78" r="10" fill="white" />
        <path d="M260 71v7l5 2" />
        <path d="M208 151V98l52-10 52 10v53" fill="#eeeaff" />
        <path d="M201 101l59-17 59 17v5H201z" fill="#cec2ff" />
        <path d="M215 100h90l-45-11z" fill="#f1edff" />
        {[213, 228, 284, 299].map((x) => (
          <path
            key={x}
            d={`M${x} 107h9v4h-2v32h2v5h-9v-5h2v-32h-2z`}
            fill="white"
          />
        ))}
        <path d="M245 148v-21a15 15 0 0130 0v21z" fill="#a699e7" />
        <path d="M251 148v-21a9 9 0 0118 0v21z" fill="#7762bf" />
        <path d="M206 148h108v4h-108zm-5 4h118v4H201z" fill="#e0dbff" />
        <path
          d="M15 156h490m-457 5h62m295 0h61m-267 0h110"
          stroke="#b8abeb"
          strokeLinecap="round"
        />
      </g>
    </svg>
  );
}
