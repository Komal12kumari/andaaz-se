/** Original illustration: a grandmother stirring gajar ka halwa on a winter morning. */
export function HeroArt({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 520 600"
      className={className}
      role="img"
      aria-label="Illustration of an Indian grandmother in a shawl, stirring gajar ka halwa in an iron kadhai"
    >
      <defs>
        <clipPath id="hero-arch">
          <path d="M20 600V250C20 112 127 10 260 10s240 102 240 240v350z" />
        </clipPath>
      </defs>
      <g clipPath="url(#hero-arch)">
        <rect width="520" height="600" fill="#EBD5B7" />
        {/* winter sun through the window */}
        <circle cx="370" cy="170" r="92" fill="#E9A23B" opacity=".42" />
        <circle cx="370" cy="170" r="58" fill="#E9A23B" opacity=".55" />
        {/* shelf with dabbas */}
        <rect x="42" y="176" width="150" height="10" rx="5" fill="#8C6A3F" />
        <rect x="58" y="116" width="48" height="60" rx="9" fill="#B9BDB5" />
        <rect x="54" y="106" width="56" height="17" rx="8" fill="#8F958C" />
        <rect x="122" y="136" width="52" height="40" rx="9" fill="#C65D3B" />
        <rect x="118" y="126" width="60" height="16" rx="8" fill="#9E452A" />

        {/* shawl and body */}
        <path d="M92 520c-4-150 42-236 158-244 126-8 194 86 196 244z" fill="#702E2E" />
        <path d="M205 292c-9 67 10 144 48 205 42-61 62-137 53-205-32-18-70-17-101 0z" fill="#66785F" />
        <path d="M128 410c35 20 65 21 96 7M309 390c35 25 69 29 99 14" fill="none" stroke="#E9A23B" strokeWidth="7" strokeLinecap="round" strokeDasharray="2 17" />
        {/* neck and face */}
        <rect x="230" y="245" width="52" height="66" rx="24" fill="#A96F4E" />
        <ellipse cx="256" cy="205" rx="76" ry="88" fill="#BD825F" />
        {/* silver hair with parting and bun */}
        <circle cx="325" cy="135" r="43" fill="#CFC8BD" />
        <path d="M178 215c-24-105 29-145 79-145 55 0 103 41 78 145-9-61-35-91-78-99-43 8-70 39-79 99z" fill="#E5DFD5" />
        <path d="M257 72v45" stroke="#A84A2B" strokeWidth="5" strokeLinecap="round" />
        {/* pallu over head */}
        <path d="M162 302c-52-153-18-264 96-264 116 0 147 110 94 264 35-41 53-106 45-175C384 37 328-4 258-4 180-4 124 43 116 136c-7 66 7 123 46 166z" fill="#C65D3B" />
        {/* face details */}
        <circle cx="256" cy="157" r="7" fill="#A32D2D" />
        <circle cx="223" cy="207" r="28" fill="none" stroke="#25231F" strokeWidth="4" />
        <circle cx="291" cy="207" r="28" fill="none" stroke="#25231F" strokeWidth="4" />
        <path d="M251 203q6-7 12 0" fill="none" stroke="#25231F" strokeWidth="4" />
        <path d="M209 211q14-15 28 0M277 211q14-15 28 0" fill="none" stroke="#25231F" strokeWidth="5" strokeLinecap="round" />
        <path d="M225 254q31 29 63 0" fill="none" stroke="#702E2E" strokeWidth="6" strokeLinecap="round" />
        <path d="M205 247q-10 10-4 23M308 247q10 10 4 23" fill="none" stroke="#8F5A3E" strokeWidth="3" strokeLinecap="round" />
        <circle cx="180" cy="247" r="10" fill="#E9A23B" />
        <circle cx="332" cy="247" r="10" fill="#E9A23B" />

        {/* counter */}
        <rect y="500" width="520" height="100" fill="#8C6A3F" />
        <rect y="500" width="520" height="12" fill="#745431" />
        {/* kadhai */}
        <path d="M118 438h284c-9 76-65 112-142 112s-133-36-142-112z" fill="#25231F" />
        <path d="M119 438c-38-12-55 24-7 36M401 438c38-12 55 24 7 36" fill="none" stroke="#25231F" strokeWidth="13" strokeLinecap="round" />
        <ellipse cx="260" cy="438" rx="144" ry="37" fill="#45413A" />
        <ellipse cx="260" cy="440" rx="125" ry="27" fill="#C04A27" />
        {[[198, 436, -20], [242, 451, 25], [292, 431, -38], [329, 446, 18], [265, 423, 5]].map(([x, y, r]) => (
          <ellipse key={`${x}-${y}`} cx={x} cy={y} rx="12" ry="5" fill="#F3E3C3" transform={`rotate(${r} ${x} ${y})`} />
        ))}
        {/* ladle and hand */}
        <path d="M309 435l86-112" stroke="#B9BDB5" strokeWidth="13" strokeLinecap="round" />
        <path d="M425 388c10-25 9-47-12-61" fill="none" stroke="#702E2E" strokeWidth="58" strokeLinecap="round" />
        <circle cx="393" cy="325" r="33" fill="#BD825F" />
        <path d="M416 350l27-21" stroke="#E9A23B" strokeWidth="12" strokeLinecap="round" />
        {/* steam */}
        <g fill="none" stroke="#FFFFFF" strokeWidth="7" strokeLinecap="round" opacity=".75">
          <path d="M163 399c-35-41 29-63-4-108" />
          <path d="M205 385c-27-31 23-52-2-86" />
          <path d="M98 414c-27-31 23-52-2-86" />
        </g>
      </g>
    </svg>
  );
}
