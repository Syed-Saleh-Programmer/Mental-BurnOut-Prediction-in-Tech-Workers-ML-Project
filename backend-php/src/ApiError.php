<?php
declare(strict_types=1);

namespace Workwell;

final class ApiError extends \RuntimeException
{
    public function __construct(public readonly int $status, public readonly string|array $detail)
    {
        parent::__construct(is_string($detail) ? $detail : 'Invalid request.');
    }
}
