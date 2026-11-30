import styles from './CircuitReview.module.css';

export function sourceBoxStyle([left, top, right, bottom]) {
  return {left: left + '%', top: top + '%', width: (right - left) + '%', height: (bottom - top) + '%'};
}

export default function SourceInspection({sourceUrl, imageRatio, part, region, tooltipId, onPointerEnter, onPointerLeave, onSelectPin}) {
  if (!sourceUrl || (!part && !region)) return null;
  const bounds = part?.bounds || region.bbox.map((value, index) =>
    100 * value / (index % 2 === 0 ? region.source_width : region.source_height));
  const [left, top, right, bottom] = bounds;
  const aspect = imageRatio || (region ? region.source_width / region.source_height : 1);
  const padX = Math.max(1.2, (right - left) * .24), padY = Math.max(1.2, (bottom - top) * .24);
  const x = Math.max(0, left - padX), y = Math.max(0, top - padY);
  const width = Math.min(100, right + padX) - x, height = Math.min(100, bottom + padY) - y;
  const ref = part ? part.component.ref : region.ref;
  return <div id={tooltipId} role={part ? "region" : "tooltip"} aria-label={part ? ref + " source details" : undefined} className={styles.sourceDetail} data-overlay={part ? 'component' : 'region'}
    data-left={left + right > 100} onPointerEnter={onPointerEnter} onPointerLeave={onPointerLeave}>
    <svg className={styles.sourceCrop} viewBox={`${x * aspect} ${y} ${width * aspect} ${height}`}
      role="img" aria-label={`Magnified source region${ref ? ' for ' + ref : ''}`}>
      <image href={sourceUrl} width={100 * aspect} height={100}/>
      <rect x={left * aspect} y={top} width={(right - left) * aspect} height={bottom - top}
        fill="none" stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke"/>
    </svg>
    {part ? <>
      <div className={styles.sourceDetailTitle}><strong>{ref}</strong><span>{part.component.value || 'Value unread'}</span>
        <span>{part.pins.length} {part.pins.length === 1 ? 'pin' : 'pins'}</span></div>
      {!!part.pins.length && <dl className={styles.sourcePinMap} aria-label={`${ref} pin to net map`}>
        {part.pins.map(pin => <div key={pin.pin}><dt>{pin.pin}</dt><dd>{pin.net ?
          <button type="button" aria-label={'Open net for ' + ref + ' pin ' + pin.pin}
            onClick={() => onSelectPin(pin.index)}>{pin.net.name || 'Unnamed net'}</button> : 'Unassigned'}</dd></div>)}
      </dl>}
    </> : <div className={styles.sourceDetailTitle}><strong>{ref || 'Review region'}</strong><span>{region.reason}</span></div>}
  </div>;
}
