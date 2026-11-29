import { money, type MoneyOptions } from "../../lib/format";

type MoneyProps = MoneyOptions & {
    value: number | string | null | undefined;
    className?: string;
};

export function Money({ value, precision, className = "" }: MoneyProps) {
    return <span className={className}>{money(value, { precision })}</span>;
}
