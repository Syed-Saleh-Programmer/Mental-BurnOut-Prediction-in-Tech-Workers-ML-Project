<?php
declare(strict_types=1);

namespace Workwell;

final class Model
{
    private array $model;
    private array $fields;
    public readonly array $schema;
    public readonly array $health;

    public function __construct()
    {
        $this->schema = Http::asset('schema');
        $this->fields = array_column($this->schema['fields'], null, 'name');
        $this->health = Http::asset('health');
        $this->model = Http::asset('model');
    }

    public function validate(array $row, int $line = 1): array
    {
        $errors = [];
        foreach ($this->fields as $key => $field) {
            $value = $row[$key] ?? null;
            if ($field['kind'] === 'category') {
                if (!is_string($value) || !in_array(trim($value), $field['options'], true)) {
                    $errors[$key] = "Choose one of " . implode(', ', $field['options']) . ".";
                } else {
                    $row[$key] = trim($value);
                }
            } elseif (!is_numeric($value) || !is_finite((float)$value)
                || $value < $field['min'] || $value > $field['max']
                || ($field['kind'] === 'integer' && (float)$value !== (float)(int)$value)) {
                $errors[$key] = "Use a valid {$field['kind']} from {$field['min']} to {$field['max']}.";
            } else {
                $row[$key] = $field['kind'] === 'integer' ? (int)$value : (float)$value;
            }
        }
        foreach (array_diff_key($row, $this->fields) as $key => $_) {
            $errors[$key] = 'Unexpected field.';
        }
        if ($errors) {
            $details = [];
            foreach ($errors as $key => $message) {
                $details[] = ['loc' => ['records', $line - 1, $key], 'msg' => $message];
            }
            throw new ApiError(422, $details);
        }
        return $row;
    }

    private function probability(array $row): float
    {
        $row['work_hours_to_sleep_ratio'] = $row['work_hours_per_week'] / ($row['sleep_hours_per_night'] * 7 + 1e-5);
        // Only stress_score matched the notebook's mental-load column names at training time.
        $row['total_mental_load'] = $row['stress_score'];
        $features = [];
        foreach ($this->model['categories'] as $name => $options) {
            foreach ($options as $value) {
                $features[] = (int)($row[$name] === $value);
            }
        }
        foreach ($this->model['numeric'] as $name) {
            $features[] = $row[$name];
        }

        $score = $this->model['bias'];
        foreach ($this->model['trees'] as $tree) {
            $node = $tree[0];
            while (is_array($node)) {
                [$index, $threshold, $left, $right] = $node;
                $node = $tree[$features[$index] <= $threshold ? $left : $right];
            }
            $score += $node;
        }

        // Isotonic calibration interpolates raw decision scores and clips at the endpoints.
        $x = $this->model['x'];
        $y = $this->model['y'];
        if ($score <= $x[0]) {
            return $y[0];
        }
        for ($i = 1; $i < count($x); $i++) {
            if ($score <= $x[$i]) {
                $fraction = ($score - $x[$i - 1]) / ($x[$i] - $x[$i - 1]);
                return $y[$i - 1] + $fraction * ($y[$i] - $y[$i - 1]);
            }
        }
        return end($y);
    }

    public function prediction(array $validated): array
    {
        $probability = $this->probability($validated);
        $threshold = $this->schema['threshold'];
        $leave = $probability >= $threshold;
        $warnings = [];
        if ($validated['years_at_company'] > $validated['years_experience']) {
            $warnings[] = 'Company tenure exceeds reported experience. This pattern also occurs in the source dataset; review the inputs.';
        }
        return [
            'employee_id' => $validated['employee_id'], 'probability' => round($probability, 8, PHP_ROUND_HALF_EVEN),
            'prediction' => (int)$leave, 'label' => $leave ? 'Intention to leave' : 'Intention to stay',
            'threshold' => $threshold, 'warnings' => $warnings,
        ];
    }

    public function predict(array $rows): array
    {
        $predictions = [];
        foreach ($rows as $i => $row) {
            Http::check(is_array($row), 'Each record must be an object.');
            $predictions[] = $this->prediction($this->validate($row, $i + 1));
        }
        return [
            'model_name' => $this->health['model_name'], 'threshold' => $this->schema['threshold'],
            'count' => count($rows), 'predictions' => $predictions,
        ];
    }
}
