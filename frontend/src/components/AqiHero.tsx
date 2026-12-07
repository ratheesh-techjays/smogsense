import type { CSSProperties } from "react";
import type { AirReport, BaselineExposure } from "../api/types";
import { aqiLevelVar, formatNumber, windowLabel } from "../lib/format";
import { AqiGauge } from "./AqiGauge";
import styles from "./AqiHero.module.css";
import { Icon } from "./ui/Icon";
import { Skeleton } from "./ui/Loaders";

interface Props {
  report: AirReport;
  baseline?: BaselineExposure;
}

export function AqiHero({ report, baseline }: Props) {
  const { category } = report;
  const vars = {
    "--level": aqiLevelVar(category.level),
    "--level-soft": aqiLevelVar(category.level, true),
  } as CSSProperties;

  return (
    <section className={`card ${styles.hero} fade-up`} style={vars} aria-labelledby="aqi-title">
      <div className={styles.top}>
        <h2 id="aqi-title" className={styles.place}>
          <Icon name="pin" size={18} />
          <span>
            {report.location.name}
            {report.location.admin && <span className="muted">, {report.location.admin}</span>}
          </span>
        </h2>
        <div className={styles.badges}>
          {report.stale && (
            <span className={styles.stale} role="status">
              <Icon name="alert" size={14} /> Showing last saved data, live feed unavailable
            </span>
          )}
          <span className={styles.live}>
            <span className={styles.pulse} aria-hidden="true" /> Updated{" "}
            {report.observed_at.slice(11, 16)}
          </span>
        </div>
      </div>

      <div className={styles.body}>
        <div className={styles.gaugeCol}>
          <AqiGauge aqi={category.aqi} level={category.level} label={category.label} />
          <p className={styles.label}>{category.label}</p>
          <p className={styles.sub}>
            Driven by {category.dominant_pollutant === "pm10" ? "PM10 (dust)" : "PM2.5 (fine smoke)"}
          </p>
        </div>

        <div className={styles.story}>
          <p className={styles.cigs}>
            Breathing today's air is like smoking{" "}
            <strong>{formatNumber(report.cigarettes_per_day, 1)} cigarettes</strong>
          </p>
          <p className="muted">
            24-hour forecast average {formatNumber(report.pm25_24h_mean, 0)} µg/m³ PM2.5. India
            NAQI: <strong>{report.india_24h_label}</strong>.
          </p>

          <ul className={styles.chips} aria-label="Pollutants and weather">
            <li>
              <span>PM2.5</span> {formatNumber(report.current_pm25, 1)} µg/m³
            </li>
            {report.current_pm10 != null && (
              <li>
                <span>PM10</span> {formatNumber(report.current_pm10, 0)} µg/m³
              </li>
            )}
            {report.current_no2 != null && (
              <li>
                <span>NO₂</span> {formatNumber(report.current_no2, 0)} µg/m³
              </li>
            )}
            {report.temperature_c != null && (
              <li>
                <Icon name="thermo" size={14} /> {formatNumber(report.temperature_c, 0)}°C
              </li>
            )}
            {report.wind_kmh != null && (
              <li>
                <Icon name="wind" size={14} /> {formatNumber(report.wind_kmh, 0)} km/h
              </li>
            )}
          </ul>
          {report.stagnant_air && (
            <p className={styles.warn}>
              <Icon name="alert" size={16} /> Light winds ahead: smog will build up near the
              ground.
            </p>
          )}
        </div>

        <dl className={styles.facts}>
          {report.best_outdoor_window && (
            <div className={styles.fact} data-tone="good">
              <dt>
                <Icon name="sun" size={16} /> Cleanest window
              </dt>
              <dd>
                {windowLabel(report.best_outdoor_window.start_hour, report.best_outdoor_window.end_hour)}
              </dd>
            </div>
          )}
          {report.worst_window && (
            <div className={styles.fact} data-tone="bad">
              <dt>
                <Icon name="alert" size={16} /> Stay in
              </dt>
              <dd>{windowLabel(report.worst_window.start_hour, report.worst_window.end_hour)}</dd>
            </div>
          )}
          <div className={styles.fact}>
            <dt>
              <Icon name="lungs" size={16} /> Your family's dose
            </dt>
            <dd>
              {baseline ? (
                <>≈ {formatNumber(baseline.cigarettes_per_day, 1)} cig/day each</>
              ) : (
                <Skeleton width={120} height={20} />
              )}
            </dd>
          </div>
          <div className={styles.fact}>
            <dt>
              <Icon name="home" size={16} /> Indoors vs outside
            </dt>
            <dd>
              {baseline ? (
                baseline.indoor_outdoor_ratio > 1 ? (
                  <>{formatNumber(baseline.indoor_outdoor_ratio, 1)}× dirtier</>
                ) : (
                  <>{formatNumber((1 - baseline.indoor_outdoor_ratio) * 100)}% cleaner</>
                )
              ) : (
                <Skeleton width={110} height={20} />
              )}
            </dd>
          </div>
        </dl>
      </div>
      <p className={styles.source}>Source: {report.source}. Forecast for the next 24 hours.</p>
    </section>
  );
}
