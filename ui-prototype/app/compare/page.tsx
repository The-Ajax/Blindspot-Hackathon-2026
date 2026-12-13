import AppHeader from "../components/AppHeader";
import StartScreen from "../components/StartScreen";
import { t } from "../../lib/i18n";

export const metadata = { title: t.start.pageTitle };

export default function ComparePage() {
  return (
    <>
      <AppHeader width="page" />
      <StartScreen />
    </>
  );
}
