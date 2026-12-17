import { cn } from "@/lib/utils";

/** Original top-down illustrations used as covers for the demo recipes. */
const palettes: Record<string, { bg: string; food: string; shade: string; garnish: string }> = {
  halwa: { bg: "#F1DFC9", food: "#C04A27", shade: "#963218", garnish: "#F3E3C3" },
  saag: { bg: "#E3E5D3", food: "#596E32", shade: "#3E501F", garnish: "#F2C45C" },
  roti: { bg: "#EFE0C4", food: "#E8B64C", shade: "#B97D23", garnish: "#8A5A1E" },
  moong: { bg: "#EEDDD0", food: "#D9902B", shade: "#AD6A14", garnish: "#8E2D1D" },
  laddu: { bg: "#E9DDD5", food: "#C58A45", shade: "#94602A", garnish: "#F4E6C8" },
  chai: { bg: "#E6D5C9", food: "#A9673E", shade: "#7C4324", garnish: "#E9C9A6" },
};

export const paletteFor = (art: string) => palettes[art] ?? palettes.halwa;

function Bowl({ food, shade, garnish }: { food: string; shade: string; garnish: string }) {
  return (
    <>
      <ellipse cx="207" cy="164" rx="116" ry="116" fill="#25231F" opacity=".09" />
      <circle cx="200" cy="150" r="118" fill="#8C6A3F" />
      <circle cx="200" cy="150" r="109" fill="#C9A66B" />
      <circle cx="200" cy="150" r="99" fill={shade} />
      <circle cx="197" cy="146" r="91" fill={food} />
      <path d="M135 148c22-42 92-58 132-20M146 186c34 25 78 25 110-2M164 114c20-13 50-14 70-2" fill="none" stroke={shade} strokeWidth="7" strokeLinecap="round" opacity=".45" />
      {[
        [168, 138, -25], [219, 123, 32], [234, 178, -48], [182, 190, 15], [202, 156, 70], [149, 172, 52],
      ].map(([x, y, r]) => (
        <ellipse key={`${x}-${y}`} cx={x} cy={y} rx="15" ry="7" fill={garnish} transform={`rotate(${r} ${x} ${y})`} />
      ))}
    </>
  );
}

function Rotis({ food, shade, garnish }: { food: string; shade: string; garnish: string }) {
  return (
    <>
      <circle cx="207" cy="162" r="120" fill="#25231F" opacity=".09" />
      <circle cx="200" cy="150" r="122" fill="#6E665C" />
      <circle cx="200" cy="150" r="112" fill="#8D857A" />
      {[[172, 171], [218, 133]].map(([cx, cy]) => (
        <g key={cx}>
          <circle cx={cx} cy={cy} r="83" fill={shade} />
          <circle cx={cx} cy={cy - 3} r="79" fill={food} />
          {[[-38, -20, 11], [12, -42, 8], [35, 14, 13], [-15, 33, 9], [2, -2, 7], [-48, 25, 6]].map(([dx, dy, r]) => (
            <circle key={`${dx}-${dy}`} cx={cx + dx} cy={cy + dy} r={r} fill={garnish} opacity=".55" />
          ))}
        </g>
      ))}
    </>
  );
}

function Laddus({ food, shade, garnish }: { food: string; shade: string; garnish: string }) {
  return (
    <>
      <circle cx="207" cy="162" r="120" fill="#25231F" opacity=".09" />
      <circle cx="200" cy="150" r="122" fill="#8C6A3F" />
      <circle cx="200" cy="150" r="112" fill="#C9A66B" />
      {[[145, 118], [228, 96], [272, 170], [132, 196], [213, 221], [197, 156]].map(([cx, cy]) => (
        <g key={`${cx}-${cy}`}>
          <circle cx={cx + 5} cy={cy + 7} r="46" fill="#25231F" opacity=".16" />
          <circle cx={cx} cy={cy} r="46" fill={shade} />
          <circle cx={cx - 6} cy={cy - 7} r="37" fill={food} />
          {[[-18, -12], [10, -23], [15, 9], [-12, 15], [-2, -3]].map(([dx, dy]) => (
            <circle key={`${dx}-${dy}`} cx={cx + dx} cy={cy + dy} r="5" fill={garnish} />
          ))}
        </g>
      ))}
    </>
  );
}

function Chai({ food, shade, garnish }: { food: string; shade: string; garnish: string }) {
  return (
    <>
      <circle cx="207" cy="164" r="118" fill="#25231F" opacity=".09" />
      <circle cx="200" cy="150" r="120" fill="#D7C4B3" />
      <circle cx="200" cy="150" r="107" fill="#F8F1E8" />
      <path d="M270 126c65-18 72 66 6 49" fill="none" stroke="#FFFFFF" strokeWidth="20" strokeLinecap="round" />
      <circle cx="200" cy="150" r="87" fill="#FFFFFF" />
      <circle cx="200" cy="150" r="74" fill={shade} />
      <circle cx="198" cy="147" r="68" fill={food} />
      <path d="M153 142c25-42 85-37 91 2 5 36-48 48-61 20-10-22 17-36 29-19" fill="none" stroke={garnish} strokeWidth="8" strokeLinecap="round" opacity=".8" />
    </>
  );
}

export function DishArt({ art, className }: { art: string; className?: string }) {
  const p = palettes[art] ?? palettes.halwa;
  const Dish = art === "roti" ? Rotis : art === "laddu" ? Laddus : art === "chai" ? Chai : Bowl;
  return (
    <svg
      viewBox="0 0 400 300"
      preserveAspectRatio="xMidYMid slice"
      className={cn("block h-full w-full", className)}
      aria-hidden="true"
    >
      <rect width="400" height="300" fill={p.bg} />
      <Dish food={p.food} shade={p.shade} garnish={p.garnish} />
    </svg>
  );
}
