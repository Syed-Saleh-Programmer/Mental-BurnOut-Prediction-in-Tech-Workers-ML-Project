<?php
declare(strict_types=1);

use Workwell\Analysis;
use Workwell\ApiError;
use Workwell\Assessment;
use Workwell\Http;
use Workwell\Imports;
use Workwell\Model;
use Workwell\Research;
use Workwell\Table;
use Workwell\Workplace;
use Workwell\WorkspaceStore;

require dirname(__DIR__) . '/vendor/autoload.php';

function predictJson(Model $model): array
{
    $rows = Http::body(['records'])['records'];
    Http::check(is_array($rows) && count($rows) >= 1 && count($rows) <= 500, 'Submit between 1 and 500 records.');
    $records = [];
    foreach ($rows as $row) {
        Http::check(is_object($row), 'Each record must be an object.');
        $records[] = (array)$row;
    }
    return $model->predict($records);
}

function dispatch(string $method, string $path): array
{
    if ($method === 'GET') {
        if (str_starts_with($path, '/resources/')) {
            Research::resource($path);
        }
        if (in_array($path, ['/docs', '/redoc', '/openapi.json'], true)) {
            $json = $path === '/openapi.json';
            header('Content-Type: ' . ($json ? 'application/json' : 'text/html; charset=utf-8'));
            readfile(Http::BUILD . $path . ($json ? '' : '.html'));
            exit;
        }
    }
    $route = "$method $path";
    if (str_starts_with($path, '/api/self-assessment')) {
        return match ($route) {
            'GET /api/self-assessment' => Http::asset('assessment'),
            'POST /api/self-assessment' => (new Assessment())->assess(),
            'POST /api/self-assessment/scenario' => (new Assessment())->scenario(),
            default => throw new ApiError(404, 'Not found.'),
        };
    }
    if (str_starts_with($path, '/api/workplace/')) {
        $workplace = new Workplace();
        return match (true) {
            $route === 'GET /api/workplace/catalog' => $workplace->catalog(),
            $route === 'GET /api/workplace/evidence' => $workplace->evidence(),
            $route === 'GET /api/workplace/example' => $workplace->example(),
            $route === 'POST /api/workplace/recommendations' => $workplace->recommendations(),
            (bool)preg_match('#^GET /api/workplace/cohort/([^/]+)$#D', $route, $m) => $workplace->cohort($m[1]),
            default => throw new ApiError(404, 'Not found.'),
        };
    }
    if (str_starts_with($path, '/api/hr/')) {
        $store = new WorkspaceStore();
        if (preg_match('#^/api/hr/analyses/([^/]+)(/.*)?$#D', $path, $m)) {
            $id = $m[1];
            $suffix = $m[2] ?? '';
            if ($method === 'DELETE' && $suffix === '') {
                if (str_starts_with($id, 'analysis_')) {
                    $store->delete($id);
                }
                return ['cleared' => true];
            }
            if ($method !== 'GET') {
                throw new ApiError(405, 'Method not allowed.');
            }
            $analysis = new Analysis($id, $store->get('analysis', $id));
            return match (true) {
                $suffix === '' => $analysis->metadata(),
                $suffix === '/overview' => $analysis->overview(),
                $suffix === '/employees' => $analysis->employees(),
                (bool)preg_match('#^/employees/([^/]+)$#D', $suffix, $m) => $analysis->employee($m[1]),
                (bool)preg_match('#^/exports/([^/]+)\.csv$#D', $suffix, $m) => $analysis->export($m[1]),
                default => throw new ApiError(404, 'Not found.'),
            };
        }
        $imports = new Imports(new Model(), $store);
        if (preg_match('#^/api/hr/imports/([^/]+)/(preview|issues\.csv|validate|analyze)$#D', $path, $m)) {
            $expected = in_array($m[2], ['preview', 'issues.csv'], true) ? 'GET' : 'POST';
            if ($method !== $expected) {
                throw new ApiError(405, 'Method not allowed.');
            }
            return $imports->process($m[1], $m[2]);
        }
        return match ($route) {
            'GET /api/hr/schema' => $imports->schema(),
            'GET /api/hr/template.csv' => $imports->template(),
            'POST /api/hr/imports' => $imports->upload(),
            'POST /api/hr/demo' => $imports->demo(),
            default => throw new ApiError(404, 'Not found.'),
        };
    }

    $model = new Model();
    $research = new Research($model);
    if ($route === 'GET /api/health') {
        // Health probes also prune expired workspaces while the app is idle.
        new WorkspaceStore();
        return $research->health();
    }
    if ($route === 'POST /api/predict/csv') {
        $file = Http::upload(['csv']);
        return Table::read($file)->predict($model) + ['filename' => $file['filename']];
    }
    return match (true) {
        $route === 'GET /api/schema' => $model->schema,
        $route === 'GET /api/research' => Http::asset('research'),
        $route === 'GET /api/overview' => $research->overview(),
        $route === 'GET /api/records' => $research->records(),
        (bool)preg_match('#^GET /api/records/([^/]+)$#D', $route, $m) => $research->record($m[1]),
        $route === 'POST /api/predict' => predictJson($model),
        $route === 'GET /api/template.csv' => Http::csv([$model->schema['defaults']], 'workwell-prediction-template.csv'),
        $route === 'GET /api/export.csv' => $research->export(),
        default => throw new ApiError(404, 'Not found.'),
    };
}

try {
    $path = rawurldecode(explode('?', $_SERVER['REQUEST_URI'], 2)[0]);
    Http::headers($path);
    Http::json(dispatch($_SERVER['REQUEST_METHOD'], rtrim($path, '/')));
} catch (ApiError $e) {
    Http::json(['detail' => $e->detail], $e->status);
} catch (Throwable $e) {
    error_log(sprintf('%s in %s on line %d', $e::class, $e->getFile(), $e->getLine()));
    Http::json(['detail' => 'The request could not be completed. Check the server logs and retry.'], 500);
}
