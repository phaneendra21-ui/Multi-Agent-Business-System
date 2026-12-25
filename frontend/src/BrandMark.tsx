import { Building2, Package, ShoppingBag, Store, UtensilsCrossed } from 'lucide-react';
import { FaAmazon } from 'react-icons/fa6';
import {
  siBurgerking,
  siCoursera,
  siHackerrank,
  siKfc,
  siMcdonalds,
  siSwiggy,
  siUdemy,
  siZomato,
} from 'simple-icons';

type BrandIconEntry = { path: string; hex: string; title: string };

const SIMPLE_BRANDS: Record<string, BrandIconEntry> = {
  mcdonalds: { path: siMcdonalds.path, hex: '#' + siMcdonalds.hex, title: siMcdonalds.title },
  "mcdonald's": { path: siMcdonalds.path, hex: '#' + siMcdonalds.hex, title: siMcdonalds.title },
  burgerking: { path: siBurgerking.path, hex: '#' + siBurgerking.hex, title: siBurgerking.title },
  'burger king': { path: siBurgerking.path, hex: '#' + siBurgerking.hex, title: siBurgerking.title },
  kfc: { path: siKfc.path, hex: '#' + siKfc.hex, title: siKfc.title },
  zomato: { path: siZomato.path, hex: '#' + siZomato.hex, title: siZomato.title },
  swiggy: { path: siSwiggy.path, hex: '#' + siSwiggy.hex, title: siSwiggy.title },
  hackerrank: { path: siHackerrank.path, hex: '#' + siHackerrank.hex, title: siHackerrank.title },
  udemy: { path: siUdemy.path, hex: '#' + siUdemy.hex, title: siUdemy.title },
  coursera: { path: siCoursera.path, hex: '#' + siCoursera.hex, title: siCoursera.title },
};

function BurgerPictogram({ size = 16 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M4 11C4 7.4 7.58 4.5 12 4.5C16.42 4.5 20 7.4 20 11H4Z" fill="#E8A23E" />
      <circle cx="9" cy="7.5" r="0.8" fill="#FFF3CF" />
      <circle cx="12.5" cy="6.6" r="0.8" fill="#FFF3CF" />
      <circle cx="15.5" cy="8" r="0.8" fill="#FFF3CF" />
      <rect x="3" y="11.5" width="18" height="2" rx="1" fill="#4BA356" />
      <rect x="3.5" y="14" width="17" height="2.6" rx="1.2" fill="#7D4322" />
      <path d="M4.5 17.5H19.5C19.5 18.88 18.38 20 17 20H7C5.62 20 4.5 18.88 4.5 17.5Z" fill="#E8A23E" />
    </svg>
  );
}

export function BrandMark({
  name,
  brandKey,
  size = 15,
  showLabel = true,
}: {
  name: string;
  brandKey?: string;
  size?: number;
  showLabel?: boolean;
}) {
  const key = (brandKey || name || '').toLowerCase().trim();
  const simple = SIMPLE_BRANDS[key];

  let iconNode = <Building2 size={size - 1} color="#586069" />;
  if (simple) {
    iconNode = (
      <svg width={size} height={size} viewBox="0 0 24 24" fill={simple.hex} role="img" aria-label={simple.title}>
        <path d={simple.path} />
      </svg>
    );
  } else if (key.includes('amazon')) {
    iconNode = <FaAmazon size={size} color="#232F3E" aria-label="Amazon" />;
  } else if (key.includes('flipkart')) {
    iconNode = <ShoppingBag size={size - 1} color="#2874F0" aria-label="Flipkart marketplace" />;
  } else if (key.includes('burger') || key.includes('grill') || key.includes('smash')) {
    iconNode = <BurgerPictogram size={size} />;
  } else if (key.includes('pack') || key.includes('fiber')) {
    iconNode = <Package size={size - 1} color="#2F7D56" />;
  } else if (key.includes('kirana') || key.includes('store') || key.includes('mart')) {
    iconNode = <Store size={size - 1} color="#4A5568" />;
  } else if (key.includes('cafe') || key.includes('food') || key.includes('restaurant')) {
    iconNode = <UtensilsCrossed size={size - 1} color="#A65E2E" />;
  }

  return (
    <span className="brand-mark-chip">
      <span className="brand-mark-icon">{iconNode}</span>
      {showLabel && <span>{name}</span>}
    </span>
  );
}
