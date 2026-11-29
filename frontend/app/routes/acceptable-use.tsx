import type { Route } from "./+types/acceptable-use";
import { LegalPage } from "../components/legal/LegalPage";
export const meta: Route.MetaFunction = () => [{ title: "Acceptable Use | DukaOS" }];
export default function AcceptableUse() { return <LegalPage document="acceptable-use" />; }
