import brinjalImg from '../assets/crops/brinjal.svg';
import cabbageImg from '../assets/crops/cabbage.svg';
import cauliflowerImg from '../assets/crops/cauliflower.svg';
import cottonImg from '../assets/crops/cotton.svg';
import genericProduceImg from '../assets/crops/generic-produce.svg';
import greenChilliImg from '../assets/crops/green-chilli.svg';
import onionImg from '../assets/crops/onion.svg';
import potatoImg from '../assets/crops/potato.svg';
import soybeanImg from '../assets/crops/soybean.svg';
import tomatoImg from '../assets/crops/tomato.svg';
import turmericImg from '../assets/crops/turmeric.svg';
import wheatImg from '../assets/crops/wheat.svg';

export type CanonicalCropKey =
  | 'onion'
  | 'tomato'
  | 'potato'
  | 'cauliflower'
  | 'cabbage'
  | 'brinjal'
  | 'green_chilli'
  | 'wheat'
  | 'soybean'
  | 'cotton'
  | 'turmeric'
  | 'generic';

export interface ResolvedCropImage {
  src: string;
  canonicalKey: CanonicalCropKey;
  isIllustrative: true;
}

const CROP_ASSETS: Record<CanonicalCropKey, string> = {
  onion: onionImg,
  tomato: tomatoImg,
  potato: potatoImg,
  cauliflower: cauliflowerImg,
  cabbage: cabbageImg,
  brinjal: brinjalImg,
  green_chilli: greenChilliImg,
  wheat: wheatImg,
  soybean: soybeanImg,
  cotton: cottonImg,
  turmeric: turmericImg,
  generic: genericProduceImg,
};

const ALIAS_TO_CANONICAL: Record<string, CanonicalCropKey> = {
  // Onion
  onion: 'onion',
  onions: 'onion',
  'red onion': 'onion',
  pyaz: 'onion',
  pyaaz: 'onion',
  kanda: 'onion',
  'प्याज': 'onion',
  'कांदा': 'onion',
  'red nashik': 'onion',
  'red nasik': 'onion',
  'red nashik onion': 'onion',
  'red nasik onion': 'onion',

  // Tomato
  tomato: 'tomato',
  tomatoes: 'tomato',
  tamatar: 'tomato',
  'टमाटर': 'tomato',
  'टोमॅटो': 'tomato',
  'vaishali tomato': 'tomato',
  'abhinav hybrid': 'tomato',

  // Potato
  potato: 'potato',
  potatoes: 'potato',
  aloo: 'potato',
  batata: 'potato',
  'आलू': 'potato',
  'बटाटा': 'potato',

  // Cauliflower
  cauliflower: 'cauliflower',
  phoolgobhi: 'cauliflower',
  'phool gobhi': 'cauliflower',
  gobhi: 'cauliflower',
  'फूलगोभी': 'cauliflower',
  'फ्लॉवर': 'cauliflower',

  // Cabbage
  cabbage: 'cabbage',
  pattagobhi: 'cabbage',
  'patta gobhi': 'cabbage',
  kobi: 'cabbage',
  'पत्तागोभी': 'cabbage',
  'कोबी': 'cabbage',

  // Brinjal
  brinjal: 'brinjal',
  eggplant: 'brinjal',
  aubergine: 'brinjal',
  baingan: 'brinjal',
  vangi: 'brinjal',
  'बैंगन': 'brinjal',
  'वांगी': 'brinjal',
  'वांगे': 'brinjal',

  // Green Chilli
  'green chilli': 'green_chilli',
  'green chili': 'green_chilli',
  chilli: 'green_chilli',
  chili: 'green_chilli',
  mirchi: 'green_chilli',
  'hari mirch': 'green_chilli',
  'hirvi mirchi': 'green_chilli',
  'हरी मिर्च': 'green_chilli',
  'हिरवी मिरची': 'green_chilli',

  // Wheat
  wheat: 'wheat',
  gehu: 'wheat',
  gehun: 'wheat',
  gahu: 'wheat',
  'गेहूं': 'wheat',
  'गेहूँ': 'wheat',
  'गहू': 'wheat',
  lokwan: 'wheat',
  'lokwan wheat': 'wheat',

  // Soybean
  soybean: 'soybean',
  soyabean: 'soybean',
  soya: 'soybean',
  'सोयाबीन': 'soybean',
  'js-335': 'soybean',
  'js 335': 'soybean',

  // Cotton
  cotton: 'cotton',
  kapas: 'cotton',
  kapus: 'cotton',
  'कपास': 'cotton',
  'कापूस': 'cotton',
  'long staple': 'cotton',

  // Turmeric
  turmeric: 'turmeric',
  haldi: 'turmeric',
  halad: 'turmeric',
  'हल्दी': 'turmeric',
  'हळद': 'turmeric',
  'salem finger': 'turmeric',
  rajapuri: 'turmeric',
};

const CATEGORY_FALLBACK: Record<string, CanonicalCropKey> = {
  grains: 'wheat',
  oilseeds: 'soybean',
  spices: 'turmeric',
  'cash crops': 'cotton',
  vegetables: 'generic',
  pulses: 'generic',
  fruits: 'generic',
};

function normalizeLabel(value?: string | null): string {
  if (!value) return '';
  return value.trim().toLowerCase().replace(/\s+/g, ' ');
}

/**
 * Resolve a local illustrative crop asset from crop name (EN/HI/MR + safe aliases)
 * with a clean category fallback and generic produce fallback.
 */
export function resolveCropImage(
  cropName?: string | null,
  category?: string | null
): ResolvedCropImage {
  const normalized = normalizeLabel(cropName);
  if (normalized) {
    // 1. Exact normalized match
    const direct = ALIAS_TO_CANONICAL[normalized];
    if (direct) {
      return { src: CROP_ASSETS[direct], canonicalKey: direct, isIllustrative: true };
    }

    // 2. Strip trailing parenthetical variety e.g. "Onion (Red Nashik)" -> "onion"
    const baseOnly = normalized.replace(/\s*\([^)]*\)\s*/g, ' ').trim().replace(/\s+/g, ' ');
    if (baseOnly && ALIAS_TO_CANONICAL[baseOnly]) {
      const key = ALIAS_TO_CANONICAL[baseOnly];
      return { src: CROP_ASSETS[key], canonicalKey: key, isIllustrative: true };
    }

    // 3. Exact token / space-bounded phrase match (e.g. "Nashik Red Onion" -> "onion")
    const padded = ` ${baseOnly || normalized} `;
    let bestKey: CanonicalCropKey | null = null;
    let bestLen = 0;
    for (const [alias, key] of Object.entries(ALIAS_TO_CANONICAL)) {
      if (alias.length > bestLen && padded.includes(` ${alias} `)) {
        bestKey = key;
        bestLen = alias.length;
      }
    }
    if (bestKey) {
      return { src: CROP_ASSETS[bestKey], canonicalKey: bestKey, isIllustrative: true };
    }
  }

  const normCat = normalizeLabel(category);
  const catKey = normCat ? CATEGORY_FALLBACK[normCat] ?? 'generic' : 'generic';
  return {
    src: CROP_ASSETS[catKey],
    canonicalKey: catKey,
    isIllustrative: true,
  };
}
