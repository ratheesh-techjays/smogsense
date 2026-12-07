import { formatInr, hourLabel, pm25Level, windowLabel } from "../lib/format";

describe("format helpers", () => {
  it("formats hours and windows", () => {
    expect(hourLabel(7)).toBe("07:00");
    expect(hourLabel(24)).toBe("00:00");
    expect(windowLabel(13, 15)).toBe("13:00–15:00");
  });

  it("maps PM2.5 to the same levels as the backend", () => {
    expect(pm25Level(5)).toBe(0);
    expect(pm25Level(35.4)).toBe(1);
    expect(pm25Level(55)).toBe(2);
    expect(pm25Level(100)).toBe(3);
    expect(pm25Level(200)).toBe(4);
    expect(pm25Level(400)).toBe(5);
  });

  it("formats rupees", () => {
    expect(formatInr(2500)).toContain("2,500");
  });
});
