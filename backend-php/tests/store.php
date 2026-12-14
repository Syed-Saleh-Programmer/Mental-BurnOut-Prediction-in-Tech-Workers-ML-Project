<?php
declare(strict_types=1);

use Workwell\ApiError;
use Workwell\WorkspaceStore;

require dirname(__DIR__) . '/vendor/autoload.php';

function assertGone(WorkspaceStore $store, string $id): void
{
    try {
        $store->get('analysis', $id);
    } catch (ApiError $error) {
        if ($error->status === 410) {
            return;
        }
        throw $error;
    }
    throw new RuntimeException('Expected an expired analysis.');
}

$db = new PDO('sqlite::memory:');
$store = new WorkspaceStore($db);
$old = $store->put('analysis', ['sample' => 1]);
$next = $store->put('analysis', ['sample' => 2]);
$db->exec('UPDATE entries SET touched = touched - 60');
$store->get('analysis', $old);
for ($i = 0; $i < 11; ++$i) {
    $store->put('import', ['sample' => $i]);
}
assertGone($store, $next);
$store->get('analysis', $old);
$db->exec('UPDATE entries SET touched = touched - 1801');
assertGone(new WorkspaceStore($db), $old);
echo "Verified PHP workspace refresh, capacity and expiry.\n";
