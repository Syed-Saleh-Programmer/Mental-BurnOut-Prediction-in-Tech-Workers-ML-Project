<?php
declare(strict_types=1);

namespace Workwell;

final class Analysis
{
    private array $config;
    private array $metrics;
    private array $rows;

    public function __construct(private string $id, private array $data)
    {
        $this->config = Http::asset('hr');
        $this->rows = $data['records'];
        $this->metrics = array_filter($this->config['metrics'], fn($k) => (bool)self::values($this->rows, $k), ARRAY_FILTER_USE_KEY);
    }

    private static function values(array $rows, string $key): array
    {
        return array_filter(array_column($rows, $key), fn($v) => $v !== null);
    }

    private static function mean(array $values, int $scale = 1): ?float
    {
        return $values ? round(array_sum($values) / count($values) * $scale, 2, PHP_ROUND_HALF_EVEN) : null;
    }

    public function metadata(): array
    {
        return [
            'analysis_id' => $this->id, 'filename' => $this->data['filename'], 'source_kind' => $this->data['source_kind'],
            'row_count' => count($this->rows), 'source_rows' => $this->data['source_rows'],
            'rejected_rows' => count(array_unique(array_column($this->data['issues'], 'row'))),
            'eligible_predictions' => array_sum(array_column($this->rows, 'model_eligible')),
            'threshold' => $this->data['threshold'], 'expires_after_minutes' => 30,
            'available_metrics' => array_keys($this->metrics),
        ];
    }

    private function selected(): array
    {
        $rows = $this->rows;
        foreach ($this->config['groups'] as $key) {
            $value = Http::query($key);
            if ($value !== '') {
                $rows = array_filter($rows, fn($r) => ($r[$key] ?? null) === $value);
            }
        }
        $prediction = Http::query('prediction');
        if (in_array($prediction, ['stay', 'leave'], true)) {
            $wanted = (int)($prediction === 'leave');
            $rows = array_filter($rows, fn($r) => ($r['prediction']['prediction'] ?? null) === $wanted);
        }
        return $rows;
    }

    public function employees(): array
    {
        $fields = [...$this->config['groups'], ...array_keys($this->config['metrics']), 'employee_id',
            'employee_name', 'source_row', 'prediction_probability', 'burnout_level'];
        [$page, $size, $sort, $direction, $search] = Http::pagination($fields, 'source_row');
        $rows = $this->selected();
        if ($search !== '') {
            $rows = array_filter($rows, static function ($row) use ($search) {
                foreach (['employee_id', 'employee_name', 'department', 'job_role', 'team', 'country'] as $key) {
                    if (mb_stripos($row[$key] ?? '', $search) !== false) {
                        return true;
                    }
                }
                return false;
            });
        }
        usort($rows, static function ($a, $b) use ($direction, $sort) {
            if (!isset($a[$sort], $b[$sort])) {
                return isset($b[$sort]) <=> isset($a[$sort]);
            }
            $cmp = is_string($a[$sort]) ? strcmp(mb_strtolower($a[$sort]), mb_strtolower($b[$sort]))
                : ($a[$sort] <=> $b[$sort]);
            return $direction === 'asc' ? $cmp : -$cmp;
        });
        return ['page' => $page, 'page_size' => $size, 'count' => count($rows),
            'records' => array_slice($rows, ($page - 1) * $size, $size)];
    }

    public function employee(string $rowId): array
    {
        foreach ($this->rows as $row) {
            if ($row['row_id'] === $rowId) {
                return $row;
            }
        }
        throw new ApiError(404, 'Employee profile not found in this analysis.');
    }

    private function groups(array $rows): array
    {
        $filters = [];
        foreach ($this->config['groups'] as $key) {
            $values = array_unique(self::values($this->rows, $key));
            if ($values) {
                sort($values, SORT_STRING);
                $filters[$key] = $values;
            }
        }
        $group = Http::query('group_by');
        $group = isset($filters[$group]) ? $group : array_key_first($filters);
        $priority = ['cbi_score', 'burnout_score', 'stress_score', 'work_hours_per_week',
            'sleep_hours_per_night', 'job_satisfaction_score'];
        $primary = array_values(array_intersect($priority, array_keys($this->metrics)))[0] ?? null;
        $groups = $buckets = [];
        if ($group) {
            foreach ($rows as $row) {
                if (isset($row[$group])) {
                    $buckets[$row[$group]][] = $row;
                }
            }
            ksort($buckets, SORT_STRING);
            foreach ($buckets as $name => $bucket) {
                $values = $primary ? self::values($bucket, $primary) : [];
                $groups[] = ['name' => (string)$name, 'count' => count($bucket),
                    'value' => $primary ? self::mean($values) : count($bucket), 'n' => count($primary ? $values : $bucket)];
            }
            usort($groups, fn($a, $b) => $b['count'] <=> $a['count']);
        }
        return [
            'groups' => array_slice($groups, 0, 12), 'group_by' => $group, 'group_keys' => array_keys($filters),
            'group_metric' => $this->metrics[$primary] ?? null, 'filters' => (object)$filters,
        ];
    }

    private function distribution(array $rows): array
    {
        $score = isset($this->metrics['cbi_score']) ? 'cbi_score' : (isset($this->metrics['burnout_score']) ? 'burnout_score' : null);
        $categories = array_count_values(self::values($rows, 'burnout_level'));
        $distribution = $relationship = [];
        if ($categories) {
            $order = array_flip(['Low', 'Moderate', 'High', 'Severe']);
            uksort($categories, fn($a, $b) => [$order[$a] ?? 4, $a] <=> [$order[$b] ?? 4, $b]);
            foreach ($categories as $name => $count) {
                $distribution[] = ['name' => (string)$name, 'count' => $count];
            }
        }
        if ($score) {
            $step = $score === 'cbi_score' ? 20 : 2;
            $counts = array_fill(0, 5, 0);
            $paired = array_fill(0, 5, []);
            foreach ($rows as $row) {
                if (isset($row[$score])) {
                    ++$counts[min(4, (int)($row[$score] / $step))];
                    if (isset($row['stress_score'])) {
                        $paired[min(4, (int)($row['stress_score'] / 2))][] = $row[$score];
                    }
                }
            }
            foreach ($counts as $i => $count) {
                if (!$categories) {
                    $distribution[] = ['name' => ($i * $step) . '–' . (($i + 1) * $step), 'count' => $count];
                }
                if ($paired[$i]) {
                    $relationship[] = ['name' => ($i * 2) . '–' . (($i + 1) * 2),
                        'count' => count($paired[$i]), 'value' => self::mean($paired[$i])];
                }
            }
        }
        return compact('distribution', 'relationship') + [
            'distribution_kind' => $categories ? 'reported_categories' : $score, 'score_metric' => $this->metrics[$score] ?? null,
        ];
    }

    public function overview(): array
    {
        $rows = $this->selected();
        $count = count($rows);
        $metrics = $insights = [];
        foreach ($this->metrics as $key => [$label, $unit]) {
            $values = self::values($rows, $key);
            $value = self::mean($values);
            $n = count($values);
            $metrics[] = compact('key', 'label', 'unit', 'value', 'n');
            if ($n && in_array($key, ['work_hours_per_week', 'sleep_hours_per_night'], true)) {
                $insights[] = 'Average ' . strtolower($label) . " is $value $unit, based on " . number_format($n) . ' responses.';
            }
        }
        $predictions = array_column(self::values($rows, 'prediction'), 'prediction');
        if (self::values($this->rows, 'prediction')) {
            $metrics[] = ['key' => 'predicted_intention', 'label' => 'Predicted intention to leave', 'unit' => '%',
                'value' => self::mean($predictions, 100), 'n' => count($predictions)];
        }
        if (self::values($this->rows, 'job_change_intention')) {
            $reported = self::values($rows, 'job_change_intention');
            $metrics[] = ['key' => 'observed_intention', 'label' => 'Reported intention to leave', 'unit' => '%',
                'value' => self::mean($reported, 100), 'n' => count($reported)];
        }
        if ($predictions) {
            $insights[] = number_format(count($predictions)) . ' of ' . number_format($count)
                . ' profiles have complete, compatible inputs for the job-change intention model.';
        }
        if (!$insights) {
            $insights[] = number_format($count) . ' profiles match the selected cohort. Metrics use only the responses provided for each indicator.';
        }
        return compact('count', 'metrics', 'insights') + ['total_count' => count($this->rows),
            'eligible_predictions' => count($predictions)] + $this->groups($rows) + $this->distribution($rows);
    }

    public function export(string $kind): never
    {
        if ($kind === 'issues') {
            $records = $this->data['issues'];
        } elseif ($kind === 'summary') {
            $summary = $this->overview();
            $records = [['label' => 'Profiles analyzed', 'value' => $summary['count'], 'n' => $summary['count'], 'unit' => 'profiles']];
            foreach ($summary['metrics'] as $metric) {
                $records[] = array_replace($records[0], array_intersect_key($metric, $records[0]));
            }
        } elseif ($kind === 'employees') {
            $records = [];
            foreach ($this->selected() as $row) {
                $row['predicted_intention'] = $row['prediction']['label'] ?? null;
                unset($row['prediction'], $row['model_missing_fields']);
                $records[] = $row;
            }
        } else {
            throw new ApiError(422, 'Unknown export type.');
        }
        Http::csv($records, "workwell-$kind.csv");
    }
}
