import React from 'react';

interface ConfidenceBarProps {
  score: number;
  showLabel?: boolean;
  unit?: '/ 100' | '%' | 'pts';
}

export const ConfidenceBar: React.FC<ConfidenceBarProps> = ({
  score,
  showLabel = true,
  unit = '/ 100'
}) => {
  const clamped = Math.max(0, Math.min(100, score || 0));

  let colorClass = 'bg-[#10B981]';
  let textClass = 'text-[#34D399]';
  let label = 'High Heuristic';

  if (clamped < 50) {
    colorClass = 'bg-[#EF4444]';
    textClass = 'text-[#F87171]';
    label = 'Low Heuristic';
  } else if (clamped < 90) {
    colorClass = 'bg-[#F59E0B]';
    textClass = 'text-[#FBBF24]';
    label = 'Review Required';
  }

  const scoreText =
    unit === '/ 100'
      ? `${clamped.toFixed(1)} / 100`
      : unit === 'pts'
      ? `${clamped.toFixed(1)} pts`
      : `${clamped.toFixed(1)}%`;

  return (
    <div className="flex flex-col gap-1 min-w-[110px]">
      <div className="flex items-center justify-between text-xs">
        <span className={`font-mono font-medium ${textClass}`}>
          {scoreText}
        </span>
        {showLabel && (
          <span className="text-[10px] text-[#94A3B8] font-normal truncate max-w-[90px]" title={label}>
            {label}
          </span>
        )}
      </div>
      <div className="w-full bg-[#1F2735] h-1.5 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${colorClass}`}
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
};
