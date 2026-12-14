<?php
declare(strict_types=1);

namespace Workwell;

use PDO;
use PDOStatement;

final class Research
{
    private PDO $db;
    private const FILTERS = ['work_mode', 'country', 'job_role'];
    private const DISPLAY = ['employee_id', 'job_role', 'country', 'work_mode', 'stress_score',
        'burnout_score', 'burnout_level', 'job_change_intention'];

    public function __construct(private Model $model)
    {
        $this->db = new PDO('sqlite:' . Http::BUILD . '/research.sqlite', options: [
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
            PDO::SQLITE_ATTR_OPEN_FLAGS => PDO::SQLITE_OPEN_READONLY,
        ]);
    }

    public function health(): array
    {
        $health = $this->model->health;
        $actual = $this->db->query('SELECT COUNT(*) FROM profiles')->fetchColumn();
        if ($actual !== $health['dataset_rows']) {
            throw new ApiError(503, 'Research dataset is incomplete.');
        }
        return $health;
    }

    public function sample(int $limit): array
    {
        return $this->db->query("SELECT * FROM profiles ORDER BY employee_id LIMIT $limit")->fetchAll();
    }

    public function record(string $id): array
    {
        Http::check((bool)preg_match('/^-?[0-9]+$/D', $id), 'Use a numeric reference ID.');
        $query = $this->db->prepare('SELECT * FROM profiles WHERE employee_id = ?');
        $query->execute([$id]);
        $row = $query->fetch();
        if (!$row) {
            throw new ApiError(404, 'Reference ID not found.');
        }
        unset($row['job_change_intention']);
        return $row;
    }

    private function cohort(string $columns, string $suffix = '', string $search = ''): PDOStatement
    {
        $conditions = ['1=1'];
        $params = [];
        foreach (self::FILTERS as $key) {
            $value = Http::query($key);
            if ($value !== '') {
                Http::check(in_array($value, $this->model->schema['categories'][$key], true), "Unknown $key: $value");
                $conditions[] = "$key = :$key";
                $params[$key] = $value;
            }
        }
        if ($search !== '') {
            $checks = [];
            foreach (['employee_id', 'job_role', 'country', 'work_mode', 'burnout_level'] as $key) {
                $checks[] = "instr(lower($key), lower(:search)) > 0";
            }
            $conditions[] = '(' . implode(' OR ', $checks) . ')';
            $params['search'] = $search;
        }
        $query = $this->db->prepare("SELECT $columns FROM profiles WHERE " . implode(' AND ', $conditions) . " $suffix");
        $query->execute($params);
        return $query;
    }

    public function records(): array
    {
        [$page, $size, $sort, $direction, $search] = Http::pagination(self::DISPLAY, 'employee_id');
        $count = $this->cohort('COUNT(*)', search: $search)->fetchColumn();
        $offset = ($page - 1) * $size;
        $order = "ORDER BY $sort $direction, employee_id LIMIT $size OFFSET $offset";
        $records = $this->cohort(implode(', ', self::DISPLAY), $order, $search)->fetchAll();
        return compact('page', 'count', 'records') + ['page_size' => $size];
    }

    public function export(): never
    {
        Http::csv($this->cohort('*', 'ORDER BY employee_id'), 'workwell-cohort.csv');
    }

    public function overview(): array
    {
        $numeric = [];
        foreach ($this->model->schema['fields'] as $field) {
            if ($field['kind'] !== 'category' && $field['name'] !== 'employee_id') {
                $numeric[$field['name']] = $field['label'];
            }
        }
        // Aggregate the moments for Pearson correlations in SQLite, without materializing 100k rows in PHP.
        $select = ['count(*) AS n', 'sum(job_change_intention) AS leaves'];
        foreach ($numeric as $key => $_) {
            $select[] = "sum($key) AS $key, sum($key * $key) AS sq_$key, sum($key * job_change_intention) AS xy_$key";
        }
        $stats = $this->cohort(implode(',', $select))->fetch();
        $n = $stats['n'];
        $leave = $stats['leaves'] ?? 0;
        $mean = static fn($sum) => $n ? round($sum / $n, 3, PHP_ROUND_HALF_EVEN) : 0;
        $corr = [];
        foreach ($numeric as $key => $label) {
            $sum = $stats[$key];
            $variance = ($n * $stats["sq_$key"] - $sum * $sum) * $leave * ($n - $leave);
            if ($variance > 0) {
                $corr[$label] = ($n * $stats["xy_$key"] - $sum * $leave) / sqrt($variance);
            }
        }
        uasort($corr, fn($a, $b) => abs($b) <=> abs($a));
        $correlations = [];
        foreach (array_slice($corr, 0, 8) as $name => $value) {
            $correlations[] = ['name' => $name, 'value' => round($value, 4)];
        }

        $levels = array_fill_keys(['Low', 'Moderate', 'High', 'Severe'], 0);
        foreach ($this->cohort('burnout_level, count(*) AS n', 'GROUP BY burnout_level') as $row) {
            $levels[$row['burnout_level']] = $row['n'];
        }
        $distribution = [];
        foreach ($levels as $name => $count) {
            $distribution[] = compact('name', 'count');
        }
        $groups = [];
        foreach (self::FILTERS as $key) {
            $groups[$key] = $this->cohort(
                "$key AS name, count(*) AS count, round(avg(job_change_intention), 5) AS turnover_rate,
                round(avg(stress_score), 2) AS stress, round(avg(burnout_score), 2) AS burnout",
                "GROUP BY $key ORDER BY count DESC, name"
            )->fetchAll();
        }
        $bins = [];
        $buckets = $this->cohort('CAST((stress_score - 1) / 2 AS INT) AS bin, count(*) AS n,
            avg(job_change_intention) AS rate', 'GROUP BY bin')->fetchAll(PDO::FETCH_UNIQUE);
        foreach (['1-3', '3-5', '5-7', '7-9', '9-10'] as $index => $name) {
            $bins[] = ['name' => $name, 'count' => $buckets[$index]['n'] ?? 0,
                'turnover_rate' => round($buckets[$index]['rate'] ?? 0, 5)];
        }
        return [
            'count' => $n, 'total_count' => $this->model->health['dataset_rows'], 'turnover_rate' => $mean($leave),
            'high_burnout_rate' => $n ? round(($levels['High'] + $levels['Severe']) / $n, 5) : 0,
            'average_stress' => $mean($stats['stress_score']), 'average_burnout' => $mean($stats['burnout_score']),
            'average_sleep' => $mean($stats['sleep_hours_per_night']), 'average_hours' => $mean($stats['work_hours_per_week']),
            'leave_count' => $leave, 'stay_count' => $n - $leave, 'burnout_distribution' => $distribution,
            'by_work_mode' => $groups['work_mode'], 'by_role' => $groups['job_role'], 'by_country' => $groups['country'],
            'stress_relationship' => $bins, 'correlations' => $correlations,
        ];
    }

    public static function resource(string $path): never
    {
        $types = ['PDF' => ['doc/research', 'application/pdf'], 'MP4' => ['doc/media', 'video/mp4'],
            'IPYNB' => ['data/notebooks', 'application/x-ipynb+json']];
        foreach (Http::asset('research')['files'] as $file) {
            if ($path !== $file['url'] || !isset($types[$file['kind']])) {
                continue;
            }
            [$dir, $type] = $types[$file['kind']];
            $source = Http::ROOT . "/$dir/" . $file['name'];
            $size = filesize($source);
            $start = 0;
            $end = $size - 1;
            header('Accept-Ranges: bytes');
            if (isset($_SERVER['HTTP_RANGE']) && preg_match('/^bytes=(\d*)-(\d*)$/D', $_SERVER['HTTP_RANGE'], $range)) {
                $start = $range[1] === '' ? max(0, $size - (int)$range[2]) : (int)$range[1];
                if ($range[1] !== '' && $range[2] !== '') {
                    $end = min($end, (int)$range[2]);
                }
                if ($start > $end) {
                    header("Content-Range: bytes */$size");
                    throw new ApiError(416, 'Range not available.');
                }
                http_response_code(206);
                header("Content-Range: bytes $start-$end/$size");
            }
            header("Content-Type: $type");
            header('Content-Length: ' . ($end - $start + 1));
            $in = fopen($source, 'rb');
            stream_copy_to_stream($in, fopen('php://output', 'wb'), $end - $start + 1, $start);
            exit;
        }
        throw new ApiError(404, 'Resource not found.');
    }
}
