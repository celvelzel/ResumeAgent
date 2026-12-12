export function Flight() {
  return (
    <svg
      className="flight"
      aria-hidden="true"
      viewBox="0 0 610 265"
      preserveAspectRatio="xMaxYMax meet"
    >
      <defs>
        <linearGradient id="fade">
          <stop stopColor="white" stopOpacity="0" />
          <stop offset=".45" stopColor="white" />
        </linearGradient>
        <mask id="mist">
          <rect width="610" height="265" fill="url(#fade)" />
        </mask>
        <linearGradient id="wing" x2=".9" y2=".4">
          <stop stopColor="#709cff" />
          <stop offset="1" stopColor="#224dd4" />
        </linearGradient>
        <linearGradient id="sky" x2="1" y2=".7">
          <stop stopColor="#e9f2ff" />
          <stop offset="1" stopColor="#b8d8ff" />
        </linearGradient>
      </defs>
      <g mask="url(#mist)">
        <path fill="url(#sky)" d="M0 0H610V265H0Z" />
        <circle cx="502" cy="112" r="63" fill="#ffb784" />
        <g fill="white" opacity=".84">
          <path d="M400 149l122-11 88-16v34zM139 112l142-27-56 20zM311 66l118-38-44 19zM442 94l122-21 46-12v11z" />
          <path d="M0 253l133-61 55 9 87-39 71 26 86-27 53 12 125-56v148H0z" />
        </g>
        <path
          fill="#b5d3ff"
          d="M0 265l150-53 80 9 140-43 64 14 118-48 58 9v112Z"
        />
        <path fill="#87aff8" d="M140 265l126-37 50 6 144-37 66 3 84-43v108Z" />
        <path fill="#6897ee" d="M240 265l207-46 32 5 131-53v94Z" />
        <path fill="#4073df" d="M333 265l123-23 64 2 90-40v61Z" />
        <path fill="#234fbd" d="M466 265l144-37v37Z" />
      </g>
      <path
        d="M22 229C143 230 230 139 168 138C111 137 170 235 304 145"
        stroke="#486fde"
        strokeWidth="2"
        strokeDasharray="6 7"
        fill="none"
      />
      <g className="plane">
        <path fill="url(#wing)" d="M196 101L480 31 308 137Z" />
        <path fill="#183784" d="M282 128L480 31 303 173Z" />
        <path fill="#87b2ff" d="M303 173L320 138 480 31Z" />
        <path fill="url(#wing)" d="M320 138L480 31 402 176Z" />
        <path
          fill="#d6e6ff"
          d="M196 101L480 31 211 103ZM320 138L480 31 325 140Z"
        />
      </g>
    </svg>
  );
}
