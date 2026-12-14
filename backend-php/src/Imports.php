<?php
declare(strict_types=1);

namespace Workwell;

final class Imports
{
    private array $config;
    private array $fields;
    private array $categories = [];

    public function __construct(private Model $model, private WorkspaceStore $store)
    {
        $this->config = Http::asset('hr');
        $this->fields = array_column($model->schema['fields'], null, 'name');
        $this->fields['job_change_intention'] = ['kind' => 'integer', 'min' => 0, 'max' => 1];
        foreach ($model->schema['categories'] as $key => $options) {
            foreach ($options as $option) {
                $this->categories[$key][mb_strtolower($option)] = $option;
            }
        }
    }

    public function schema(): array
    {
        return array_intersect_key($this->config, array_flip(['fields', 'max_rows', 'max_bytes']));
    }

    private function preview(Table $table, string $id, string $filename): array
    {
        $normalize = fn($s) => preg_replace('/[^a-z0-9]/', '', strtolower($s));
        $aliases = $this->config['aliases'];
        foreach ($this->config['fields'] as $field) {
            $aliases[$normalize($field['key'])] ??= $field['key'];
        }
        $mapping = [];
        foreach ($table->headers as $header) {
            $target = $aliases[$normalize($header)] ?? '';
            $mapping[$header] = in_array($target, $mapping, true) ? '' : $target;
        }
        return [
            'import_id' => $id, 'filename' => $filename, 'sheets' => $table->sheets, 'sheet' => $table->sheet,
            'headers' => $table->headers, 'row_count' => count($table->rows),
            'preview' => array_map(fn($r) => (object)$r, array_slice($table->rows, 0, 20)),
            'mapping' => (object)$mapping, 'fields' => $this->config['fields'],
        ];
    }

    public function upload(): array
    {
        $file = Http::upload(['csv', 'xlsx']);
        $table = Table::read($file);
        $id = $this->store->put('import', [
            'kind' => $file['kind'], 'filename' => $file['filename'],
            'content' => base64_encode(file_get_contents($file['path'])), 'issues' => [],
        ]);
        return $this->preview($table, $id, $file['filename']);
    }

    public function process(string $id, string $action): array
    {
        $draft = $this->store->get('import', $id);
        if ($action === 'issues.csv') {
            Http::csv($draft['issues'], 'workwell-import-issues.csv');
        }
        if ($action === 'preview') {
            $sheet = Http::query('sheet', max: 128) ?: null;
        } else {
            $input = Http::body(['mapping'], ['sheet', 'burnout_scale', 'accept_valid_rows']);
            $sheet = $input['sheet'] ?? null;
            Http::check($sheet === null || (is_string($sheet) && mb_strlen($sheet) <= 128), 'Invalid worksheet name.');
            Http::check(is_object($input['mapping']) && count((array)$input['mapping']) <= 200, 'Invalid column mapping.');
            $input += ['burnout_scale' => 'source10', 'accept_valid_rows' => false];
            Http::check(in_array($input['burnout_scale'], ['source10', 'cbi100'], true), 'Choose a valid burnout scale.');
            Http::check(is_bool($input['accept_valid_rows']), 'Choose whether to accept valid rows.');
        }
        $path = tempnam(sys_get_temp_dir(), 'import');
        try {
            file_put_contents($path, base64_decode($draft['content'], true));
            $table = Table::read(['path' => $path, 'kind' => $draft['kind']], $sheet);
        } finally {
            unlink($path);
        }
        if ($action === 'preview') {
            return $this->preview($table, $id, $draft['filename']);
        }
        [$records, $issues] = $this->validate($table, (array)$input['mapping'], $input['burnout_scale']);
        if ($action === 'validate') {
            $draft['issues'] = $issues;
            $this->store->updateDraft($id, $draft);
            return [
                'total_rows' => count($table->rows), 'valid_rows' => count($records),
                'rejected_rows' => count($table->rows) - count($records),
                'eligible_predictions' => array_sum(array_column($records, 'model_eligible')),
                'issues' => array_slice($issues, 0, 100), 'issue_count' => count($issues),
                'preview' => array_slice($records, 0, 5),
            ];
        }
        Http::check((bool)$records, 'No valid employee rows are available. Review the issues and correct your file or mapping.');
        Http::check(!$issues || $input['accept_valid_rows'], 'Review the rejected rows and explicitly choose to analyze the valid rows.');
        return $this->analyze($records, $issues, $draft['filename'], count($table->rows), $id);
    }

    private function convert(string $key, string $text): int|float|string
    {
        $field = $this->fields[$key] ?? null;
        if ($key === 'employee_id' || ($key !== 'cbi_score' && (!$field || $field['kind'] === 'category'))) {
            Http::check(mb_strlen($text) <= 200, 'Text must be 200 characters or fewer.');
            return $this->categories[$key][mb_strtolower($text)] ?? $text;
        }
        if (in_array($key, ['therapy_access', 'uses_therapy', 'ai_tools_daily', 'seeks_mental_health_support', 'job_change_intention'], true)) {
            $text = match (strtolower($text)) {
                'yes', 'true' => '1', 'no', 'false' => '0', default => $text,
            };
        }
        if ($key === 'salary_usd' && str_starts_with($text, '$')) {
            $text = trim(substr($text, 1));
        }
        if (preg_match('/^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$/D', $text)) {
            $text = str_replace(',', '', $text);
        }
        Http::check(is_numeric($text), 'Use a valid number.');
        $value = (float)$text;
        [$min, $max] = $this->config['domain'][$key] ?? [$field['min'], $field['max']];
        if (str_ends_with($key, '_score') && !in_array($key, ['phq9_score', 'gad7_score', 'cbi_score'], true)) {
            [$min, $max] = [0, 10];
        }
        Http::check(is_finite($value) && $value >= $min && $value <= $max, "Use a finite value from $min to $max.");
        Http::check(($field['kind'] ?? '') !== 'integer' || $value == (int)$value, 'Use a whole number.');
        return $value == (int)$value ? (int)$value : $value;
    }

    private function validate(Table $table, array $mapping, string $scale): array
    {
        $allowed = array_column($this->config['fields'], 'key');
        $indicators = [...array_keys($this->config['metrics']), 'burnout_level'];
        $mapping = array_filter($mapping, fn($target) => $target !== '');
        foreach ($mapping as $source => $target) {
            Http::check(in_array((string)$source, $table->headers, true) && in_array($target, $allowed, true),
                'The column mapping contains an unknown source or destination.');
            if ($target === 'burnout_score' && $scale === 'cbi100') {
                $mapping[$source] = 'cbi_score';
            }
        }
        Http::check(count(array_unique($mapping)) === count($mapping), 'Map each destination field only once.');
        Http::check((bool)array_intersect($indicators, $mapping), 'Map at least one wellbeing indicator.');
        $idKey = array_search('employee_id', $mapping, true);
        $ids = $idKey === false ? [] : array_count_values(array_map(fn($r) => trim((string)$r[$idKey]), $table->rows));
        $issues = $records = [];
        foreach ($table->rows as $line => $cells) {
            $record = ['row_id' => "row-$line", 'source_row' => $line];
            $start = count($issues);
            foreach ($mapping as $source => $target) {
                $text = trim((string)$cells[$source]);
                try {
                    if ($target === 'employee_id') {
                        Http::check($text !== '', 'A mapped employee ID cannot be blank.');
                        Http::check($ids[$text] === 1, 'Duplicate employee ID. Use one row per employee.');
                    }
                    $record[$target] = $text === '' ? null : $this->convert($target, $text);
                } catch (ApiError $error) {
                    $issues[] = ['row' => $line, 'field' => (string)$source, 'message' => $error->detail,
                        'value' => mb_substr($text, 0, 100)];
                }
            }
            $present = array_keys(array_filter($record, fn($v) => $v !== null));
            if (!array_intersect($indicators, $present)) {
                $issues[] = ['row' => $line, 'field' => 'Wellbeing indicators',
                    'message' => 'This row has no usable wellbeing indicator.', 'value' => ''];
            }
            if (count($issues) !== $start) {
                continue;
            }
            $missing = array_values(array_diff(array_keys($this->model->schema['defaults']), $present));
            $reason = $missing ? 'Missing ' . count($missing) . ' model inputs.' : '';
            if (!$missing) {
                try {
                    $this->model->validate(array_intersect_key($record, $this->model->schema['defaults']));
                } catch (ApiError) {
                    $reason = 'One or more fields fall outside the saved model’s categories or training ranges.';
                }
            }
            $records[] = $record + [
                'model_eligible' => $reason === '', 'model_missing_fields' => $missing, 'model_reason' => $reason,
                'prediction' => null, 'prediction_probability' => null,
            ];
        }
        return [$records, $issues];
    }

    public function demo(): array
    {
        $sample = (new Research($this->model))->sample(5000);
        $keys = array_keys($sample[0]);
        $table = new Table($keys, array_combine(range(2, count($sample) + 1), $sample));
        [$records, $issues] = $this->validate($table, array_combine($keys, $keys), 'source10');
        return $this->analyze($records, $issues, 'Research dataset sample (5,000 profiles)', $this->model->health['dataset_rows']);
    }

    private function analyze(array $records, array $issues, string $filename, int $sourceRows, ?string $draftId = null): array
    {
        foreach ($records as &$record) {
            if ($record['model_eligible']) {
                $row = array_intersect_key($record, $this->model->schema['defaults']);
                $record['prediction'] = $this->model->prediction($this->model->validate($row));
                $record['prediction_probability'] = $record['prediction']['probability'];
            }
        }
        unset($record);
        $data = compact('records', 'issues', 'filename') + [
            'source_kind' => $draftId ? 'upload' : 'demo', 'source_rows' => $sourceRows,
            'threshold' => $this->model->schema['threshold'],
        ];
        $id = $this->store->put('analysis', $data, $draftId);
        return (new Analysis($id, $data))->metadata();
    }

    public function template(): never
    {
        $keys = ['employee_id', 'department', 'job_role', 'work_mode', 'stress_score', 'burnout_score',
            'sleep_hours_per_night', 'work_hours_per_week', 'manager_support_score', 'job_satisfaction_score'];
        $sample = [];
        foreach ((new Research($this->model))->sample(3) as $row) {
            $row['department'] = 'Example team';
            $sample[] = array_combine($keys, array_map(fn($key) => $row[$key], $keys));
        }
        Http::csv($sample, 'workwell-example-template.csv');
    }
}
