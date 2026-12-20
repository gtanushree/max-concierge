const PATHS = {
  arrow: "M7 17L17 7M9 7h8v8",
  back: "M15 5l-7 7 7 7",
  shield: "M12 3l7 3v5.5c0 4.4-3 7.9-7 9.5-4-1.6-7-5.1-7-9.5V6zM8.8 12.2l2.2 2.2 4.3-4.4",
  tick: "M6 12.5l4 4 8-9",
  cross: "M7 7l10 10M17 7L7 17",
  cart: "M3 4h2l2.2 10.5h10.5L20 7H6.3M9 19h.01M17 19h.01",
  tabs: "M4 7h15v12H4zM7 4h13v11",
  record: "M3.5 5h17v14h-17zM12 9.5a2.5 2.5 0 110 5 2.5 2.5 0 010-5",
  ban: "M12 4a8 8 0 110 16 8 8 0 010-16M6.5 6.5l11 11",
  badge: "M12 3l7 3v5.5c0 4.4-3 7.9-7 9.5-4-1.6-7-5.1-7-9.5V6z",
  search: "M11 4.5a6.5 6.5 0 110 13 6.5 6.5 0 010-13M16 16l4 4",
  picture: "M4 5h16v14H4zM4 16l4.5-4.5 4 4 3-3L20 17M15 9h.01",
} as const;

export function Icon({ name, size = 22 }: { name: keyof typeof PATHS; size?: number }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
