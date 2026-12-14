import i18next, { type TFunction } from "i18next";
import en from "../i18n/locales/en.json";

export async function englishT(): Promise<TFunction> {
  const i18n = i18next.createInstance();
  await i18n.init({ lng: "en", resources: { en: { translation: en } }, interpolation: { escapeValue: false } });
  return i18n.t;
}
