import { CATEGORY_COLORS } from '../../utils/chartColors';
import type { Evaluation } from '../../services/conservationApi';

const pct = (value: number) => `${Math.round(value * 100)}%`;

/**
 * How well the conservation-risk model performs, reported with its limits (Objective IV, FR-18, NFR-08).
 * Every number comes from the ML service's evaluation of its own held-out data, never typed in here.
 */
const ModelEvaluation = ({ accuracy, evaluation }: { accuracy: number; evaluation: Evaluation }) => {
  const { per_class: perClass, confusion_matrix: cm } = evaluation;
  return (
    <div className="dash-panel dash-eval">
      <div className="dash-panel__head">
        <div>
          <h2 className="dash-panel__title">How Accurate Is the Model?</h2>
          <p className="dash-panel__subtitle">
            Measured on {evaluation.holdout_size} species the model never saw while training
          </p>
        </div>
        <span className="dash-panel__badge">SYNTHETIC DATA</span>
      </div>

      <dl className="dash-eval__stats">
        <div><dt>Holdout accuracy</dt><dd>{pct(accuracy)}</dd></div>
        <div><dt>5-fold cross-validation</dt><dd>{pct(evaluation.cv_accuracy_mean)} <small>&plusmn; {pct(evaluation.cv_accuracy_std)}</small></dd></div>
        <div><dt>Always guess the most common class</dt><dd>{pct(evaluation.majority_baseline)}</dd></div>
      </dl>

      <div className="dash-eval__tables">
        <div className="dash-eval__scroll" tabIndex={0} role="region" aria-label="Per-class precision and recall">
          <table className="dash-eval__table">
            <caption>Per-class results</caption>
            <thead><tr><th scope="col">Category</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">Species</th></tr></thead>
            <tbody>
              {perClass.map(row => (
                <tr key={row.category}>
                  <th scope="row"><span className="dash-eval__dot" style={{ background: CATEGORY_COLORS[row.category] }} aria-hidden="true" />{row.category}</th>
                  <td>{pct(row.precision)}</td><td>{pct(row.recall)}</td><td>{row.support}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="dash-eval__scroll" tabIndex={0} role="region" aria-label="Confusion matrix">
          <table className="dash-eval__table dash-eval__matrix">
            <caption>Confusion matrix (rows: true category, columns: predicted)</caption>
            <thead><tr><th scope="col"><span className="visually-hidden">True category</span></th>{cm.labels.map(l => <th key={l} scope="col">{l}</th>)}</tr></thead>
            <tbody>
              {cm.matrix.map((row, i) => (
                <tr key={cm.labels[i]}>
                  <th scope="row">{cm.labels[i]}</th>
                  {row.map((n, j) => <td key={j} className={i === j ? 'dash-eval__hit' : undefined}>{n}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <p className="dash-panel__note">
        Precision is how often a predicted category was right; recall is how many species of a category were found.
        The training data are synthetic and include random noise, so these figures show how well the model learned that
        dataset, not how well it would classify real species. Neighbouring categories are confused most.
      </p>
    </div>
  );
};

export default ModelEvaluation;
