"use strict";

function isBannerActive(offer, todayString) {
  const isRealDate = value => {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const date = new Date(`${value}T00:00:00Z`);
    return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value;
  };
  if (!offer || typeof offer !== "object" || offer.enabled !== true) return false;
  if (typeof offer.title !== "string" || !offer.title.trim()
      || typeof offer.message !== "string" || !offer.message.trim()
      || typeof offer.code !== "string" || !offer.code.trim()) return false;
  if (!isRealDate(todayString) || !isRealDate(offer.start_date)
      || !isRealDate(offer.end_date) || offer.start_date > offer.end_date) return false;
  return offer.start_date <= todayString && todayString <= offer.end_date;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { isBannerActive };
}