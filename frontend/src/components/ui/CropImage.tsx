import React, { useState } from 'react';
import { Sprout } from 'lucide-react';
import { API_BASE_URL } from '../../api/client';
import { useLanguage } from '../../context/LanguageContext';
import { resolveCropImage } from '../../utils/cropImages';

export function resolveCropMediaUrl(src?: string | null): string {
  const trimmed = src?.trim() || '';
  if (!trimmed) return '';
  if (trimmed.startsWith('/api/v1/')) {
    const apiOrigin = API_BASE_URL.replace(/\/api\/v1\/?$/, '');
    return `${apiOrigin}${trimmed}`;
  }
  return trimmed;
}

interface CropImageProps {
  src?: string | null;
  alt: string;
  cropName?: string | null;
  category?: string;
  className?: string;
  showAttributionBadge?: boolean;
}

/**
 * Render a farmer-provided crop image when available, or fall back to a
 * local illustrative crop SVG with an explicit "Illustrative Demo Image" label.
 */
export const CropImage: React.FC<CropImageProps> = ({
  src,
  alt,
  cropName,
  category,
  className = 'h-44 w-full',
  showAttributionBadge = true,
}) => {
  const { t } = useLanguage();
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const [localFailed, setLocalFailed] = useState(false);

  const trimmedSrc = resolveCropMediaUrl(src);
  const useFarmerImage = Boolean(trimmedSrc) && failedSrc !== trimmedSrc;

  if (useFarmerImage) {
    return (
      <img
        src={trimmedSrc}
        alt={alt}
        loading="lazy"
        onError={() => setFailedSrc(trimmedSrc)}
        className={`block object-cover ${className}`}
      />
    );
  }

  const resolved = resolveCropImage(cropName, category);

  if (localFailed) {
    return (
      <div
        className={`flex flex-col items-center justify-center bg-gradient-to-br from-forest-50 via-offwhite to-gold-50 text-forest-700 ${className}`}
      >
        <Sprout className="h-8 w-8 text-leaf-600" aria-hidden="true" />
        <span className="mt-1.5 text-xs font-semibold text-forest-800">
          {category || t.marketplace.noImageFallback}
        </span>
      </div>
    );
  }

  return (
    <div className={`relative overflow-hidden bg-offwhite ${className}`}>
      <img
        src={resolved.src}
        alt={alt}
        loading="lazy"
        onError={() => setLocalFailed(true)}
        className="block h-full w-full object-cover"
      />
      {showAttributionBadge && (
        <span
          className="pointer-events-none absolute bottom-2.5 right-2.5 max-w-[65%] truncate rounded-md border border-forest-200/80 bg-white/90 px-2 py-0.5 text-[10px] font-semibold text-forest-900 shadow-sm backdrop-blur-[2px]"
        >
          {t.marketplace.illustrativeDemoImage}
        </span>
      )}
    </div>
  );
};
