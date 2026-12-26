import React from 'react';
import { GRADE_COLORS } from '../nutrigrade';
import { useT } from '../i18n';
import './NutriGradeMark.css';

// HPB Nutri-Grade mark: the grade and the sugar per 100 mL. Menus must show it next to every C or D
// drink (the backend's `label_required`); A and B are optional, so they stay off to keep the menu calm.
// `grade` is { grade, sugar_percent, label_required } made from the item's info.nutri_grade (null when it has none).
function NutriGradeMark({ grade, size = 'sm' }) {
    const t = useT();
    if (!grade?.label_required) return null;
    const sugar = grade.sugar_percent == null ? '' : t('nutri.sugar', { percent: grade.sugar_percent });
    return (
        <span className={`nutri-mark nutri-mark-${size}`} role="img" aria-label={`Nutri-Grade ${grade.grade}${sugar && `, ${sugar}`}`}>
            <span className="nutri-mark-letter" style={{ background: GRADE_COLORS[grade.grade] }}>{grade.grade}</span>
            <span className="nutri-mark-text">
                <span>Nutri-Grade</span>
                {sugar && <strong>{sugar}</strong>}
            </span>
        </span>
    );
}

export default NutriGradeMark;
