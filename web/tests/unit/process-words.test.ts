import { describe, expect, it } from "vitest";
import {
  chainWords,
  fasterSlower,
  heroMonths,
  lessMore,
  moreFewer,
  n1,
  paybackWords,
  signedDollars,
  tone,
} from "../../src/process/words";

describe("process words", () => {
  it("lessMore turns option minus today into words", () => {
    expect(lessMore(-110)).toBe("$110 less");
    expect(lessMore(35.4)).toBe("$35 more");
    expect(lessMore(0.3)).toBe("same cost");
    expect(lessMore(-1234)).toBe("$1,234 less");
  });
  it("fasterSlower handles one day, many days and the same", () => {
    expect(fasterSlower(-4.2)).toBe("4.2 days faster");
    expect(fasterSlower(1)).toBe("1 day slower");
    expect(fasterSlower(0.4)).toBe("same speed");
  });
  it("moreFewer rounds to whole mistakes in 100", () => {
    expect(moreFewer(6.6)).toBe("7 more wrong in 100");
    expect(moreFewer(-2.2)).toBe("2 fewer wrong in 100");
    expect(moreFewer(0.2)).toBe("same mistakes");
  });
  it("tone: lower is better, small is the same", () => {
    expect(tone(-5)).toBe("g");
    expect(tone(5)).toBe("l");
    expect(tone(0.1)).toBe("n");
  });
  it("signed numbers use a real minus sign", () => {
    expect(signedDollars(-88)).toBe("−$88");
    expect(signedDollars(3)).toBe("+$3");
    expect(signedDollars(0.2)).toBe("$0");
    expect(n1(-0.04)).toBe("0");
  });
  it("chain and payback words", () => {
    expect(chainWords(1)).toBe("Always");
    expect(chainWords(0)).toBe("Never");
    expect(chainWords(0.48)).toBe("About 5 in 10");
    expect(paybackWords(4.5)).toBe("pays back in 4.5 mo");
    expect(paybackWords(0)).toBeNull();
    expect(paybackWords(null)).toBe("never pays back");
    expect(heroMonths(4.5)).toBe(5);
    expect(heroMonths(4.4)).toBe(4);
  });
});
