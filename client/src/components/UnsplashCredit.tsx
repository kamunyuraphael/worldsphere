import type { UnsplashCredit as UnsplashCreditData } from '../data/unsplashCredits.generated';
import './UnsplashCredit.css';

interface Props {
  credit?: UnsplashCreditData;
  /** Use on a dark/photo background where the default translucent-dark chip would be low-contrast. */
  variant?: 'dark' | 'light';
}

/**
 * Required by Unsplash's API Guidelines wherever a photo obtained through
 * their API is displayed: a visible credit linking to the photographer's
 * profile and to Unsplash, both carrying utm_source/utm_medium (already
 * baked into `credit.profileUrl` by scripts/refresh-unsplash-credits.mjs).
 * Until the photographer's name has been fetched (see unsplashCredits.generated.ts), it still
 * credits the source: a link to the photo's Unsplash page, which names the photographer (FR-16).
 */
const UnsplashCredit = ({ credit, variant = 'dark' }: Props) => {
  if (!credit) return null;
  if (!credit.name) {
    return (
      <span className={`unsplash-credit unsplash-credit--${variant}`}>
        <a href={`${credit.photoPage}${credit.photoPage.includes('?') ? '&' : '?'}utm_source=worldsphere&utm_medium=referral`} target="_blank" rel="noopener noreferrer">Photo</a> on{' '}
        <a href="https://unsplash.com/?utm_source=worldsphere&utm_medium=referral" target="_blank" rel="noopener noreferrer">Unsplash</a>
      </span>
    );
  }
  return (
    <span className={`unsplash-credit unsplash-credit--${variant}`}>
      Photo by <a href={credit.profileUrl} target="_blank" rel="noopener noreferrer">{credit.name}</a> on{' '}
      <a href={`https://unsplash.com/?utm_source=worldsphere&utm_medium=referral`} target="_blank" rel="noopener noreferrer">Unsplash</a>
    </span>
  );
};

export default UnsplashCredit;
