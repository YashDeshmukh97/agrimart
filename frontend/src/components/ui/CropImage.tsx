import React, { useState } from 'react';
import { Sprout } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';

interface CropImageProps {
  src?: string | null;
  alt: string;
  category?: string;
  className?: string;
}

/**
 * Render a crop image from PostgreSQL image_urls with a graceful fallback placeholder
 * when no URL exists or image loading fails.
 */
export const CropImage: React.FC<CropImageProps> = ({
  src,
  alt,
  category,
  className = 'h-44 w-full',
}) => {
  const { t } = useLanguage();
  const [failed, setFailed] = useState(false);

  if (!src || failed) {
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
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className={`object-cover ${className}`}
    />
  );
};
