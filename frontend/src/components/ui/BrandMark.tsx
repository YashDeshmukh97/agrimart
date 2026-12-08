import React from 'react';

interface BrandMarkProps {
  className?: string;
}

export const BrandMark: React.FC<BrandMarkProps> = ({ className = 'h-10 w-10' }) => {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className={`shrink-0 rounded-xl shadow-sm ${className}`}
    >
      <rect width="64" height="64" rx="16" fill="#174D35" />
      <path
        d="M32 48V24M32 28C32 20 25 14 17 15C17 23 23 29 32 28ZM32 32C32 23 39 16 48 17C48 25 41 32 32 32Z"
        stroke="#E5B94B"
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M21 48H43" stroke="#4F9D69" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
};
