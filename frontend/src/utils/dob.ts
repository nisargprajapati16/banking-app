const ISO_DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;
const EARLIEST_ALLOWED_DOB = "1900-01-01";
const MIN_BANKING_AGE_YEARS = 18;
const MAX_AGE_YEARS = 120;

function isLeapYear(year: number): boolean {
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

function formatDateParts(year: number, month: number, day: number): string {
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

/**
 * Returns the current UTC calendar date in strict `YYYY-MM-DD` format.
 */
export function getUtcTodayDateString(now: Date = new Date()): string {
  return formatDateParts(
    now.getUTCFullYear(),
    now.getUTCMonth() + 1,
    now.getUTCDate(),
  );
}

/**
 * Computes UTC-aligned Date of Birth bounds matching backend registration rules:
 * - `minDob`: `max("1900-01-01", todayUtc - 120 years)` (mapping Feb 29 -> Mar 1 in non-leap years)
 * - `maxDob`: latest 18+ eligible DOB relative to `todayUtc`
 * - `todayUtc`: current UTC calendar date (`YYYY-MM-DD`)
 */
export function getDobBounds(now: Date = new Date()): {
  minDob: string;
  maxDob: string;
  todayUtc: string;
} {
  const year = now.getUTCFullYear();
  const month = now.getUTCMonth() + 1;
  const day = now.getUTCDate();
  const todayUtc = formatDateParts(year, month, day);

  const rollingMinYear = year - MAX_AGE_YEARS;
  const rollingMinDob =
    month === 2 && day === 29 && !isLeapYear(rollingMinYear)
      ? formatDateParts(rollingMinYear, 3, 1)
      : formatDateParts(rollingMinYear, month, day);
  const minDob =
    rollingMinDob > EARLIEST_ALLOWED_DOB ? rollingMinDob : EARLIEST_ALLOWED_DOB;

  const maxDobYear = year - MIN_BANKING_AGE_YEARS;
  const maxDob =
    month === 2 && day === 29 && !isLeapYear(maxDobYear)
      ? formatDateParts(maxDobYear, 2, 28)
      : formatDateParts(maxDobYear, month, day);

  return { minDob, maxDob, todayUtc };
}

/**
 * Validates a Date of Birth string against backend UTC registration rules in strict check order.
 * Returns `null` when valid, or an exact human-readable validation error message when invalid.
 */
export function validateDateOfBirth(
  value: string,
  now: Date = new Date(),
): string | null {
  // 1. Presence check
  if (value.trim() === "") {
    return "Date of birth is required.";
  }

  // 2. Strict YYYY-MM-DD format & Gregorian calendar validity (round-trip UTC Date check)
  const match = ISO_DATE_PATTERN.exec(value);
  if (!match) {
    return "Date of birth must be a valid calendar date in YYYY-MM-DD format.";
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);

  if (year < 1 || month < 1 || month > 12 || day < 1 || day > 31) {
    return "Date of birth must be a valid calendar date in YYYY-MM-DD format.";
  }

  const utcDate = new Date(Date.UTC(year, month - 1, day));
  utcDate.setUTCFullYear(year, month - 1, day);
  if (
    utcDate.getUTCFullYear() !== year ||
    utcDate.getUTCMonth() + 1 !== month ||
    utcDate.getUTCDate() !== day
  ) {
    return "Date of birth must be a valid calendar date in YYYY-MM-DD format.";
  }

  const { minDob, todayUtc } = getDobBounds(now);

  // 3. Non-future check (checked before minimum age so future dates get the future-date error)
  if (value > todayUtc) {
    return "Date of birth cannot be in the future.";
  }

  // 4. Minimum banking age (18+ years old; Feb 29 -> Mar 1 in non-leap 18th year)
  const eighteenthYear = year + MIN_BANKING_AGE_YEARS;
  const eighteenthBirthday =
    month === 2 && day === 29 && !isLeapYear(eighteenthYear)
      ? formatDateParts(eighteenthYear, 3, 1)
      : formatDateParts(eighteenthYear, month, day);

  if (todayUtc < eighteenthBirthday) {
    return "Registrants must be at least 18 years old.";
  }

  // 5. Reasonable lower bound (>= 1900-01-01 and within last 120 years)
  if (value < minDob) {
    return "Date of birth is outside the acceptable range (must be on or after 1900-01-01 and within the last 120 years).";
  }

  return null;
}
