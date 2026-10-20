import { cn } from "@/lib/utils"

/** Бубенчик на кончике рога; покачивается вокруг точки крепления (класс jester-bell). */
function Bell({ x, y, delay }: { x: number; y: number; delay: string }) {
  return (
    <g className="jester-bell" style={{ animationDelay: delay }}>
      <circle cx={x} cy={y} r={1.6} fill="#b45309" />
      <circle cx={x} cy={y + 6.5} r={5.5} fill="#facc15" stroke="#b45309" strokeWidth={1.2} />
      <path d={`M${x - 3} ${y + 8} h6`} stroke="#92400e" strokeWidth={1.2} strokeLinecap="round" />
      <circle cx={x - 1.8} cy={y + 4.6} r={1.3} fill="#fff" opacity={0.75} />
    </g>
  )
}

/**
 * Шапка шута: три рога с бубенчиками и ободок с ромбами.
 * Цвета нарочно яркие и одинаковые в обеих темах — это костюм, а не интерфейс.
 */
export function JesterHat({ className }: { className?: string }) {
  return (
    <svg
      viewBox="-6 -4 132 90"
      className={cn("overflow-visible", className)}
      aria-hidden
      focusable="false"
    >
      <g stroke="#1f2937" strokeOpacity={0.35} strokeWidth={1.2} strokeLinejoin="round">
        {/* Левый рог: красный с тёмной изнанкой */}
        <path d="M26 66 C 20 48, 12 34, 6 16 C 24 24, 42 40, 52 62 Z" fill="#ef4444" />
        <path d="M26 66 C 20 48, 12 34, 6 16 C 14 32, 24 46, 38 64 Z" fill="#b91c1c" />
        {/* Правый рог: зелёный */}
        <path d="M94 66 C 100 48, 108 34, 114 16 C 96 24, 78 40, 68 62 Z" fill="#22c55e" />
        <path d="M94 66 C 100 48, 108 34, 114 16 C 106 32, 96 46, 82 64 Z" fill="#15803d" />
        {/* Центральный рог: фиолетовый, самый высокий */}
        <path d="M42 62 C 48 40, 54 20, 60 4 C 66 20, 72 40, 78 62 Z" fill="#a855f7" />
        <path d="M60 4 C 66 20, 72 40, 78 62 L 60 62 Z" fill="#7e22ce" />
        {/* Ободок */}
        <path d="M18 64 Q 60 54 102 64 L 102 78 Q 60 68 18 78 Z" fill="#2563eb" />
      </g>
      {/* Ромбы на ободке */}
      <g fill="#facc15">
        <path d="M32 66 l4 -4 l4 4 l-4 4 Z" />
        <path d="M56 63 l4 -4 l4 4 l-4 4 Z" />
        <path d="M80 66 l4 -4 l4 4 l-4 4 Z" />
      </g>
      <Bell x={6} y={16} delay="0s" />
      <Bell x={60} y={4} delay="-0.4s" />
      <Bell x={114} y={16} delay="-0.8s" />
    </svg>
  )
}
