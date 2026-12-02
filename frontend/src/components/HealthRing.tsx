import React from 'react';
import { motion } from 'framer-motion';

interface HealthRingProps {
  rate: number; // 0..1
  state: 'closed' | 'open' | 'half_open';
  size?: number;
}

export const HealthRing: React.FC<HealthRingProps> = ({ rate, state, size = 44 }) => {
  const strokeWidth = 4;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - Math.max(0, Math.min(1, rate)));

  const color =
    state === 'open'
      ? '#FF2A6D'
      : state === 'half_open'
      ? '#FFB800'
      : '#00FFA3';

  return (
    <div className="relative flex items-center justify-center" style={{ width: size, height: size }}>
      <motion.svg
        width={size}
        height={size}
        className="-rotate-90"
        animate={{ scale: state === 'closed' ? [1, 1.04, 1] : [1, 1.08, 1] }}
        transition={{ repeat: Infinity, duration: state === 'closed' ? 3 : 1.2 }}
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke="rgba(255,255,255,0.08)"
          strokeWidth={strokeWidth}
        />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="transparent"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: dashOffset }}
          transition={{ duration: 0.8, ease: 'easeOut' }}
        />
      </motion.svg>
      <span className="absolute text-[10px] font-mono font-bold text-slate-200">
        {Math.round(rate * 100)}%
      </span>
    </div>
  );
};
